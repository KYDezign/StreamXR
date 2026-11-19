# Граф связей компонентов

Сформирован: 2026-11-19 15:01

```mermaid
graph LR
  n0["legacy"] -->|1| n1["(корень)"]
  n2["tests"] -->|10| n3["streamxr"]
  n4["frontend/src"] -.->|invoke: 69| n5["frontend/src-tauri/src"]
```

Сплошные стрелки: импорты между компонентами. Пунктир: вызовы команд Tauri из интерфейса в Rust.
