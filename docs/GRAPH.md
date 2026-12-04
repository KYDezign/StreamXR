# Граф связей компонентов

Сформирован: 2026-12-04 13:24

```mermaid
graph LR
  n0["legacy"] -->|1| n1["(корень)"]
  n2["tests"] -->|10| n3["streamxr"]
  n4["work"] -->|4| n1["(корень)"]
  n5[".quarantine"] -.->|invoke: 4| n4["work"]
  n6["frontend/src"] -.->|invoke: 72| n4["work"]
  n4["work"] -.->|invoke: 95| n4["work"]
```

Сплошные стрелки: импорты между компонентами. Пунктир: вызовы команд Tauri из интерфейса в Rust.
