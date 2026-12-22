//! Клиент MCP: запускает MCP-серверы программ (stdio) или подключается по HTTP,
//! получает список инструментов и вызывает их.

use serde::Serialize;
use serde_json::{json, Value};
use std::collections::{HashMap, VecDeque};
use std::process::Stdio;
use std::sync::{Arc, Mutex as StdMutex};
use std::time::Duration;
use tauri::State;
use tokio::io::{AsyncBufReadExt, AsyncWriteExt, BufReader};
use tokio::process::{Child, ChildStdin, Command};
use tokio::sync::{oneshot, Mutex};

const PROTOCOL: &str = "2025-03-26";

type Pending = Arc<StdMutex<HashMap<u64, oneshot::Sender<Value>>>>;
type Logs = Arc<StdMutex<VecDeque<String>>>;

enum Transport {
    Stdio {
        #[allow(dead_code)]
        child: Child,
        stdin: ChildStdin,
        pending: Pending,
        logs: Logs,
    },
    Http {
        url: String,
        client: reqwest::Client,
        session: Option<String>,
    },
}

struct Server {
    transport: Transport,
    next_id: u64,
}

#[derive(Default)]
pub struct McpState {
    servers: Mutex<HashMap<String, Arc<Mutex<Server>>>>,
    pids: StdMutex<HashMap<String, u32>>,
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ConnectInfo {
    server_name: String,
    tools: Vec<Value>,
}

#[cfg(windows)]
fn kill_tree(pid: u32) {
    use std::os::windows::process::CommandExt;
    let _ = std::process::Command::new("taskkill")
        .args(["/PID", &pid.to_string(), "/T", "/F"])
        .creation_flags(0x0800_0000)
        .output();
}

#[cfg(not(windows))]
fn kill_tree(_pid: u32) {}

/// Останавливает все запущенные серверы (при закрытии окна).
pub fn kill_all(state: &McpState) {
    let pids: Vec<u32> = state
        .pids
        .lock()
        .unwrap()
        .drain()
        .map(|(_, pid)| pid)
        .collect();
    for pid in pids {
        kill_tree(pid);
    }
}

fn with_logs(msg: &str, logs: &Logs) -> String {
    let lines: Vec<String> = logs.lock().unwrap().iter().cloned().collect();
    if lines.is_empty() {
        msg.to_string()
    } else {
        format!("{msg}. Вывод сервера:\n{}", lines.join("\n"))
    }
}

async fn http_post(
    client: &reqwest::Client,
    url: &str,
    session: &mut Option<String>,
    msg: &Value,
    want_id: Option<u64>,
) -> Result<Option<Value>, String> {
    let mut req = client
        .post(url)
        .header("Content-Type", "application/json")
        .header("Accept", "application/json, text/event-stream")
        .json(msg);
    if let Some(s) = session.as_ref() {
        req = req.header("Mcp-Session-Id", s.as_str());
    }
    let resp = req
        .send()
        .await
        .map_err(|e| format!("Нет связи с {url}: {e}"))?;

    if let Some(h) = resp.headers().get("mcp-session-id") {
        if let Ok(v) = h.to_str() {
            *session = Some(v.to_string());
        }
    }
    let status = resp.status();
    let ctype = resp
        .headers()
        .get("content-type")
        .and_then(|v| v.to_str().ok())
        .unwrap_or("")
        .to_string();
    let body = resp.text().await.map_err(|e| e.to_string())?;
    if !status.is_success() {
        return Err(format!("HTTP {status}: {body}"));
    }

    let id = match want_id {
        Some(id) => id,
        None => return Ok(None),
    };

    if ctype.contains("text/event-stream") {
        for line in body.lines() {
            if let Some(data) = line.strip_prefix("data:") {
                if let Ok(v) = serde_json::from_str::<Value>(data.trim()) {
                    if v.get("id").and_then(|x| x.as_u64()) == Some(id) {
                        return Ok(Some(v));
                    }
                }
            }
        }
        Err("В ответе сервера нет данных.".into())
    } else {
        serde_json::from_str::<Value>(&body)
            .map(Some)
            .map_err(|e| format!("Неверный ответ сервера: {e}"))
    }
}

impl Server {
    async fn request(
        &mut self,
        method: &str,
        params: Value,
        timeout: Duration,
    ) -> Result<Value, String> {
        self.next_id += 1;
        let id = self.next_id;
        let msg = json!({ "jsonrpc": "2.0", "id": id, "method": method, "params": params });

        let reply: Value = match &mut self.transport {
            Transport::Stdio {
                stdin,
                pending,
                logs,
                ..
            } => {
                let (tx, rx) = oneshot::channel();
                pending.lock().unwrap().insert(id, tx);
                let mut line = msg.to_string();
                line.push('\n');
                if let Err(e) = stdin.write_all(line.as_bytes()).await {
                    pending.lock().unwrap().remove(&id);
                    return Err(with_logs(&format!("Не удалось отправить запрос: {e}"), logs));
                }
                let _ = stdin.flush().await;
                match tokio::time::timeout(timeout, rx).await {
                    Ok(Ok(v)) => v,
                    Ok(Err(_)) => return Err(with_logs("Сервер завершил работу", logs)),
                    Err(_) => {
                        pending.lock().unwrap().remove(&id);
                        return Err(with_logs("Сервер не ответил вовремя", logs));
                    }
                }
            }
            Transport::Http {
                url,
                client,
                session,
            } => {
                let got = http_post(client, url, session, &msg, Some(id)).await?;
                got.ok_or_else(|| "Пустой ответ сервера.".to_string())?
            }
        };

        if let Some(err) = reply.get("error") {
            let text = err
                .get("message")
                .and_then(|m| m.as_str())
                .unwrap_or("ошибка сервера");
            return Err(text.to_string());
        }
        Ok(reply.get("result").cloned().unwrap_or(Value::Null))
    }

    async fn notify(&mut self, method: &str) -> Result<(), String> {
        let msg = json!({ "jsonrpc": "2.0", "method": method });
        match &mut self.transport {
            Transport::Stdio { stdin, .. } => {
                let mut line = msg.to_string();
                line.push('\n');
                stdin
                    .write_all(line.as_bytes())
                    .await
                    .map_err(|e| e.to_string())?;
                stdin.flush().await.map_err(|e| e.to_string())?;
                Ok(())
            }
            Transport::Http {
                url,
                client,
                session,
            } => {
                http_post(client, url, session, &msg, None).await?;
                Ok(())
            }
        }
    }

    async fn list_tools(&mut self) -> Result<Vec<Value>, String> {
        let result = self
            .request("tools/list", json!({}), Duration::from_secs(60))
            .await?;
        Ok(result
            .get("tools")
            .and_then(|t| t.as_array())
            .cloned()
            .unwrap_or_default())
    }
}

fn spawn_stdio(command_line: &str) -> Result<(Transport, Option<u32>), String> {
    let mut cmd = Command::new("cmd");
    cmd.stdin(std::process::Stdio::null());
    cmd.arg("/C")
        .arg(command_line)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .kill_on_drop(true);
    #[cfg(windows)]
    cmd.creation_flags(0x0800_0000);

    let mut child = cmd
        .spawn()
        .map_err(|e| format!("Не удалось запустить «{command_line}»: {e}"))?;
    let pid = child.id();
    let stdin = child.stdin.take().ok_or("Нет входного потока сервера.")?;
    let stdout = child.stdout.take().ok_or("Нет выходного потока сервера.")?;
    let stderr = child.stderr.take().ok_or("Нет потока ошибок сервера.")?;

    let pending: Pending = Arc::new(StdMutex::new(HashMap::new()));
    let logs: Logs = Arc::new(StdMutex::new(VecDeque::new()));

    let p2 = pending.clone();
    tauri::async_runtime::spawn(async move {
        let mut lines = BufReader::new(stdout).lines();
        while let Ok(Some(line)) = lines.next_line().await {
            if let Ok(v) = serde_json::from_str::<Value>(&line) {
                let is_reply = v.get("result").is_some() || v.get("error").is_some();
                if let (true, Some(id)) = (is_reply, v.get("id").and_then(|i| i.as_u64())) {
                    let tx = p2.lock().unwrap().remove(&id);
                    if let Some(tx) = tx {
                        let _ = tx.send(v);
                    }
                }
            }
        }
        p2.lock().unwrap().clear();
    });

    let l2 = logs.clone();
    tauri::async_runtime::spawn(async move {
        let mut lines = BufReader::new(stderr).lines();
        while let Ok(Some(line)) = lines.next_line().await {
            let mut q = l2.lock().unwrap();
            q.push_back(line);
            while q.len() > 20 {
                q.pop_front();
            }
        }
    });

    Ok((
        Transport::Stdio {
            child,
            stdin,
            pending,
            logs,
        },
        pid,
    ))
}

async fn handshake(server: &mut Server) -> Result<(String, Vec<Value>), String> {
    let init = server
        .request(
            "initialize",
            json!({
                "protocolVersion": PROTOCOL,
                "capabilities": {},
                "clientInfo": { "name": "StreamXR", "version": "0.1.0" }
            }),
            Duration::from_secs(180),
        )
        .await?;
    server.notify("notifications/initialized").await?;
    let name = init
        .get("serverInfo")
        .and_then(|s| s.get("name"))
        .and_then(|n| n.as_str())
        .unwrap_or("MCP")
        .to_string();
    let tools = server.list_tools().await?;
    Ok((name, tools))
}

async fn disconnect_inner(id: &str, state: &McpState) {
    let removed = { state.servers.lock().await.remove(id) };
    let pid = state.pids.lock().unwrap().remove(id);
    if let Some(pid) = pid {
        kill_tree(pid);
    }
    drop(removed);
}

#[tauri::command]
pub async fn mcp_connect(
    id: String,
    transport: String,
    target: String,
    state: State<'_, McpState>,
) -> Result<ConnectInfo, String> {
    let target = target.trim().to_string();
    if target.is_empty() {
        return Err("Не указана команда запуска или адрес.".into());
    }
    disconnect_inner(&id, &state).await;

    let (transport_obj, pid) = match transport.as_str() {
        "stdio" => spawn_stdio(&target)?,
        "http" => {
            let client = reqwest::Client::builder()
                .timeout(Duration::from_secs(120))
                .build()
                .map_err(|e| e.to_string())?;
            (
                Transport::Http {
                    url: target.clone(),
                    client,
                    session: None,
                },
                None,
            )
        }
        _ => return Err("Неизвестный тип подключения.".into()),
    };

    let mut server = Server {
        transport: transport_obj,
        next_id: 0,
    };

    let (server_name, tools) = match handshake(&mut server).await {
        Ok(v) => v,
        Err(e) => {
            if let Some(p) = pid {
                kill_tree(p);
            }
            return Err(e);
        }
    };

    state
        .servers
        .lock()
        .await
        .insert(id.clone(), Arc::new(Mutex::new(server)));
    if let Some(p) = pid {
        state.pids.lock().unwrap().insert(id, p);
    }
    Ok(ConnectInfo { server_name, tools })
}

#[tauri::command]
pub async fn mcp_disconnect(id: String, state: State<'_, McpState>) -> Result<(), String> {
    disconnect_inner(&id, &state).await;
    Ok(())
}

#[tauri::command]
pub async fn mcp_status(state: State<'_, McpState>) -> Result<Vec<String>, String> {
    let ids: Vec<String> = state.servers.lock().await.keys().cloned().collect();
    Ok(ids)
}

#[tauri::command]
pub async fn mcp_tools(id: String, state: State<'_, McpState>) -> Result<Vec<Value>, String> {
    let srv = { state.servers.lock().await.get(&id).cloned() };
    let srv = srv.ok_or_else(|| "Коннектор не подключён.".to_string())?;
    let mut guard = srv.lock().await;
    guard.list_tools().await
}

#[tauri::command]
pub async fn mcp_call(
    id: String,
    tool: String,
    arguments: Option<Value>,
    state: State<'_, McpState>,
) -> Result<String, String> {
    let srv = { state.servers.lock().await.get(&id).cloned() };
    let srv = srv.ok_or_else(|| "Коннектор не подключён.".to_string())?;
    let mut guard = srv.lock().await;
    let result = guard
        .request(
            "tools/call",
            json!({ "name": tool, "arguments": arguments.unwrap_or_else(|| json!({})) }),
            Duration::from_secs(120),
        )
        .await?;

    mcp_result_text(&result)
}

#[cfg(test)]
mod mcp_result_tests {
    use super::*;
    #[test]
    fn structured_receipts_survive_when_the_tool_omits_legacy_text() {
        let data = json!({"object_id":"item7","remaining":2});
        assert_eq!(mcp_result_text(&json!({"structuredContent":data})).unwrap(), data.to_string());
        assert!(mcp_result_text(&json!({"isError":true,"structuredContent":data})).is_err());
        assert_eq!(mcp_result_text(&json!({"structuredContent":data,"content":[{"type":"text","text":"known format"}]})).unwrap(), "known format");
    }
}

fn mcp_result_text(result: &Value) -> Result<String, String> {
    let text = result
        .get("content")
        .and_then(|c| c.as_array())
        .map(|items| {
            items
                .iter()
                .filter_map(|c| c.get("text").and_then(|t| t.as_str()))
                .collect::<Vec<_>>()
                .join("\n")
        })
        .unwrap_or_default();

    let text = if text.trim().is_empty() {
        result.get("structuredContent").filter(|v| !v.is_null()).map(Value::to_string).unwrap_or(text)
    } else { text };

    if result
        .get("isError")
        .and_then(|b| b.as_bool())
        .unwrap_or(false)
    {
        return Err(if text.is_empty() {
            "Инструмент вернул ошибку.".to_string()
        } else {
            text
        });
    }
    Ok(text)
}
