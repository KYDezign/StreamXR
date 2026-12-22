use serde_json::{json, Value};
use std::fs::{self, File};
use std::io::{BufRead, BufReader, Seek, SeekFrom};
use std::path::Path;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

fn now() -> f64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs_f64()
}

fn read(path: &Path) -> Option<Value> {
    serde_json::from_slice(&fs::read(path).ok()?).ok()
}

// Keep only complete lines. An incomplete write is retried on the next tick.
#[derive(Default)]
struct Journal {
    offset: u64,
    turn: Option<String>,
    last: f64,
}

impl Journal {
    fn advance(&mut self, path: &Path, job: &Value, start: f64) {
        let Ok(file) = File::open(path) else { return };
        let mut reader = BufReader::new(file);
        if reader
            .get_ref()
            .metadata()
            .map(|m| m.len() < self.offset)
            .unwrap_or(false)
        {
            self.offset = 0;
        }
        if reader.seek(SeekFrom::Start(self.offset)).is_err() {
            return;
        }
        let mut line = Vec::new();
        loop {
            line.clear();
            if reader.read_until(b'\n', &mut line).unwrap_or(0) == 0 || line.last() != Some(&b'\n')
            {
                break;
            }
            self.offset += line.len() as u64;
            let Ok(row) = serde_json::from_slice::<Value>(&line) else {
                continue;
            };
            let at = row["t"].as_f64().unwrap_or(0.0) / 1000.0;
            if at < start || at > now() + 2.0 {
                continue;
            }
            let Some(turn) = row["taskId"].as_str() else {
                continue;
            };
            if self.turn.is_none()
                && row["type"] == "request"
                && job["request"].is_string()
                && row["text"] == job["request"]
                && row["project"] == job["project"]
            {
                self.turn = Some(turn.to_owned());
            }
            if self.turn.as_deref() == Some(turn) {
                self.last = self.last.max(at);
            }
        }
    }
}

fn watch(profile: &Path, id: &str, idle: u32, limit: u32) -> Result<Value, String> {
    if id.len() != 32
        || !id
            .bytes()
            .all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c))
    {
        return Err("Некорректный ID поручения".into());
    }
    if idle == 0 || limit == 0 {
        return Err("Интервалы должны быть больше нуля".into());
    }
    let bridge = profile.join("stream-core/mcp");
    let name = format!("{id}.json");
    let active = bridge.join("active").join(&name);
    let inbox = bridge.join("inbox").join(&name);
    let result = bridge.join("results").join(&name);
    let job = read(&inbox)
        .or_else(|| read(&active))
        .or_else(|| read(&result))
        .ok_or("Поручение не найдено")?;
    let submitted = job["submittedAt"].as_f64();
    let start = submitted.unwrap_or_else(now);
    let mut journal = Journal::default();
    let mut saw_inbox = false;
    let mut progress = start;
    loop {
        let clock = now();
        let receipt = read(&result);
        let claimed = active.is_file();
        if claimed {
            if saw_inbox {
                progress = clock;
                saw_inbox = false;
            }
            journal.advance(&profile.join("journal.jsonl"), &job, start);
            progress = progress.max(journal.last);
        } else {
            saw_inbox = true;
        }
        let alive = read(&bridge.join("desktop.json")).and_then(|v| v["seen"].as_f64());
        let elapsed = (clock - start).max(0.0) as u64;
        let quiet = (clock - progress).max(0.0) as u64;
        let event = if receipt.is_some() {
            "result"
        } else if elapsed >= limit as u64 {
            "deadline"
        } else if alive.map_or(clock - start > 20.0, |t| clock - t > 20.0) {
            "desktop_offline"
        } else if quiet >= idle as u64 {
            if claimed {
                "no_progress"
            } else {
                "not_accepted"
            }
        } else {
            ""
        };
        if !event.is_empty() {
            return Ok(
                json!({"schema_version":1,"subject":format!("streamxr/jobs/{id}"),
                "observed_at_unix":clock as u64,
                "id":id,"event":event,"accepted":claimed || receipt.is_some(),
                "elapsed_seconds":submitted.map(|_| elapsed),"quiet_seconds":submitted.map(|_| quiet),
                "turn":receipt.as_ref().and_then(|r|r["turnId"].as_str()).or(journal.turn.as_deref()),
                "status":receipt.as_ref().and_then(|v|v["status"].as_str()),
                "summary":receipt.as_ref().and_then(|v|v["summary"].as_str()).map(|s|s.chars().take(650).collect::<String>())}),
            );
        }

        std::thread::sleep(Duration::from_secs(1));
    }
}

fn main() {
    let args: Vec<_> = std::env::args_os().skip(1).collect();
    let run = (|| {
        if args.len() != 4 {
            return Err("Параметры: PROFILE ID IDLE_SECONDS DEADLINE_SECONDS".to_owned());
        }
        let number = |i: usize| {
            args[i]
                .to_str()
                .unwrap_or("")
                .parse::<u32>()
                .map_err(|_| "Некорректный интервал".to_owned())
        };
        watch(
            Path::new(&args[0]),
            args[1].to_str().unwrap_or(""),
            number(2)?,
            number(3)?,
        )
    })();
    match run {
        Ok(value) => println!("{value}"),
        Err(e) => {
            eprintln!("{e}");
            std::process::exit(1)
        }
    }
}
