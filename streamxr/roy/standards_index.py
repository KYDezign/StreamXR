"""Public reference notes for local technical dialogue. No project facts or executable instructions."""
import re

# The URLs are source metadata. They are never opened in response to a chat message.
INDEX = (
    (r"61512|isa[ -]?88",
     "Классическая ISA-88. Процедурная иерархия Procedure > Unit Procedure > Operation > Phase. "
     "Классическая физическая Enterprise > Site > Area > Process Cell > Unit > Equipment Module > Control Module. "
     "Не переносить автоматически все уровни на каждое новое издание.",
     "https://www.isa.org/documents/d/isa-public/isa-88-00-01-preview"),
    (r"61131",
     "IEC 61131-3 изд. 3. Языки ST, IL (устарел, ещё включён), LD, FBD. SFC — элементы структурирования. "
     "Программы могут запускаться периодическими и событийными задачами.",
     "https://elstandard.se/documents/preview/1290501"),
    (r"61511|pfdavg|\bsil\b",
     "SIL — уровень полноты безопасности функции. Низкая частота запросов, средняя вероятность опасного отказа "
     "по запросу PFDavg. SIL 1 [0,01; 0,1), SIL 2 [0,001; 0,01), SIL 3 [0,0001; 0,001). "
     "Левая граница включена, правая исключена. Эти диапазоны не определяют требуемый SIL установки.",
     "https://www.exida.com/images/uploads/IEC_61508_Certification_Program_FAQ_1-2011.pdf#page=8"),
    (r"62443|sl-[tac]\b",
     "IEC 62443. SL-T — целевой уровень по риску для зоны или канала. SL-A — фактически достигнутый. "
     "SL-C — возможности системы или компонента при правильной настройке без компенсирующих мер.",
     "https://programs.isa.org/hubfs/06%20-%20ASCI/0920-ISASecure-Certifications-Guide-FINAL.pdf#page=8"),
    (r"o-pas|opaf",
     "O-PAS и OPAF. Модель ISA-95 (IEC 62264), защита IEC 62443, связь OCF через OPC UA (IEC 62541), "
     "инженерный обмен IEC 62714. L1 измерение и воздействие, L2 мониторинг и управление. Распределённые узлы DCN.",
     "https://opcconnect.opcfoundation.org/2024/09/compliance-corner-8/"),
    (r"opc\s*ua|62541|pa-dim",
     "OPC UA — IEC 62541. Адресное пространство — граф узлов с атрибутами и типизированными ссылками. "
     "PA-DIM — независимая от вендора и протокола информационная модель полевых приборов.",
     "https://reference.opcfoundation.org/specs/OPC-10000-3/4.4",
     "https://opcfoundation.org/markets-collaboration/pa-dim/"),
    (r"22400|\boee\b",
     "ISO 22400-2 задаёт определения, формулы, единицы и параметры производственных KPI. "
     "OEE = доступность × производительность × доля годной продукции, все множители в долях.",
     "https://www.iso.org/standard/54497.html"),
    (r"61499",
     "IEC 61499 — распределяемая сеть функциональных блоков. Связи событий отделены от данных. "
     "В базовом блоке алгоритм выбирает автомат ECC. IEC 61131-3 допускает задачи по времени или событию.",
     "https://eclipse.dev/4diac/doc/intro/iec61499.html"),
    (r"13849|62061",
     "Для машин ISO 13849-1 задаёт PL a–e, IEC 62061 — SIL 1–3. Лишь сопоставление диапазонов PFH "
     "при высоком или непрерывном спросе: PL b+c охватывают SIL 1, d — 2, e — 3. PL a без аналога. "
     "Сертификаты не взаимозаменяемы.",
     "https://webstore.iec.ch/en/publication/59927",
     "https://dguv.de/medien/fb-holzundmetall/veranst/dokumente/2023/02_funktionale-sicherheit_hr-schulz-basten.pdf#page=23"),
    (r"61508|61511",
     "IEC 61508 базовый для электрических, электронных и программируемых электронных систем. "
     "IEC 61511 — применение к SIS в процессных производствах. Для функции проверяют PFDavg либо PFH, "
     "архитектурные ограничения и систематическую способность SC элементов. Расчёта случайных отказов недостаточно.",
     "https://webstore.iec.ch/en/publication/24241",
     "https://www.iec.ch/functional-safety/faq"),
)


def lookup(question):
    if not isinstance(question,str):
        return []
    return [note for pattern,note,*_ in INDEX if re.search(pattern,question[:5500],re.I)]
