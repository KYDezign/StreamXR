import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: win
    visible: true
    width: 1280
    height: 820
    minimumWidth: 980
    minimumHeight: 600
    title: "СТРИМ XR"
    color: cBg

    // --- Цвета. Временный набор: заменить токенами из STREAM (legacy/tokens).
    readonly property color cBg: "#10151A"
    readonly property color cPanel: "#161D24"
    readonly property color cRaised: "#1D262F"
    readonly property color cLine: "#2A3540"
    readonly property color cText: "#E8ECF0"
    readonly property color cMuted: "#8A97A4"
    readonly property color cAccent: "#3FA9F5"
    readonly property color cGood: "#5BC48A"
    readonly property color cBad: "#E5675B"

    // --- Состояние
    property int mode: 0                 // 0 разработка, 1 презентация, 2 монтаж
    property string page: "work"         // work или раздел персонализации
    property var providers: []
    property var models: []
    property string provider: ""
    property string model: ""
    property bool keyOk: false
    property bool busy: false
    property string banner: ""
    property var usage: ({})
    property var learn: ({})

    readonly property var modeNames: ["Разработка", "Презентация", "Монтаж"]
    readonly property var modeIds: ["dev", "pres", "montage"]
    readonly property var personal: ["Модель СТРИМ", "Агенты", "Скилы", "Коннекторы", "Плагины", "Редакторы", "Справочники"]
    readonly property var emptyHints: [
        "Выберите режим и задайте вопрос. Ответы можно оценивать: так СТРИМ запоминает, что сработало.",
        "Режим презентаций: структура, тексты слайдов, отчёты. Подключение PowerPoint появится на следующем этапе.",
        "Режим монтажа: сценарий и раскадровка. Подключение видеоинструментов появится позже."
    ]

    function fmt(n) { return Number(n || 0).toLocaleString(Qt.locale(), "f", 0) }

    function refreshUsage() { usage = JSON.parse(backend.usageJson()) }

    function usageLine() {
        var s = "Токены: за месяц " + fmt(usage.month) + ", всего " + fmt(usage.total)
        if (usage.balance && usage.balance.length > 0) {
            var parts = []
            for (var i = 0; i < usage.balance.length; i++)
                parts.push(usage.balance[i].name + " " + fmt(usage.balance[i].value))
            s += ". Остаток: " + parts.join(", ")
        } else {
            s += ". Остаток: нет данных"
        }
        s += ". Сброс: " + (usage.reset ? usage.reset : "не задан")
        return s
    }

    function sendMessage() {
        var t = input.text.trim()
        if (t === "" || busy) return
        chatModel.append({ who: "user", msg: t, expId: 0, outcome: 0 })
        input.text = ""
        busy = true
        backend.send(t, modeIds[mode])
    }

    function reloadModels() {
        keyOk = backend.hasKey(provider)
        if (keyOk) backend.loadModels(provider)
        else banner = "Нужен ключ API. Нажмите «Ключ API» вверху справа."
    }

    Component.onCompleted: {
        providers = JSON.parse(backend.providersJson())
        var sel = JSON.parse(backend.selectionJson())
        provider = sel.provider
        model = sel.model
        refreshUsage()
        reloadModels()
    }

    Connections {
        target: backend
        function onModelsLoaded(payload) {
            var d = JSON.parse(payload)
            if (d.ok) {
                banner = ""
                models = d.models
                model = d.selected
                modelBox.currentIndex = models.indexOf(d.selected)
            } else {
                banner = d.error + " " + d.hint
            }
            refreshUsage()
        }
        function onChatReply(payload) {
            var d = JSON.parse(payload)
            busy = false
            if (d.ok) {
                chatModel.append({ who: "assistant", msg: d.text, expId: d.id, outcome: 0 })
            } else {
                chatModel.append({ who: "error", msg: d.error + (d.hint ? "\n" + d.hint : ""), expId: 0, outcome: 0 })
            }
        }
        function onBalanceLoaded(payload) { refreshUsage() }
        function onUsageChanged() { refreshUsage() }
    }

    ListModel { id: chatModel }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        // ===================== Боковая панель =====================
        Rectangle {
            Layout.preferredWidth: 264
            Layout.fillHeight: true
            color: win.cPanel

            Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: win.cLine }

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 18
                spacing: 6

                Text {
                    text: "СТРИМ XR"
                    color: win.cText
                    font.pixelSize: 22
                    font.bold: true
                    font.letterSpacing: 1.5
                    Layout.bottomMargin: 18
                }

                Text { text: "Проекты"; color: win.cMuted; font.pixelSize: 13 }
                Text {
                    text: "Проектов пока нет. Создание и подключение проектов появится на следующем этапе."
                    color: win.cMuted
                    font.pixelSize: 12
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                    Layout.bottomMargin: 18
                }

                Text { text: "Персонализация"; color: win.cMuted; font.pixelSize: 13; Layout.topMargin: 6 }
                Repeater {
                    model: win.personal
                    delegate: Rectangle {
                        required property string modelData
                        Layout.fillWidth: true
                        height: 34
                        radius: 6
                        color: win.page === modelData ? win.cRaised : (hover.hovered ? win.cRaised : "transparent")
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            anchors.left: parent.left
                            anchors.leftMargin: 10
                            text: modelData
                            color: win.page === modelData ? win.cText : win.cMuted
                            font.pixelSize: 14
                        }
                        HoverHandler { id: hover }
                        TapHandler {
                            onTapped: {
                                win.page = modelData
                                if (modelData === "Модель СТРИМ") win.learn = JSON.parse(backend.journalStatsJson())
                            }
                        }
                    }
                }

                Item { Layout.fillHeight: true }
                Text { text: "версия " + backend.appVersion(); color: win.cMuted; font.pixelSize: 11 }
            }
        }

        // ===================== Основная область =====================
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            // --- Верхняя панель: режимы и провайдер
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 60
                color: win.cBg
                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: win.cLine }

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 18
                    anchors.rightMargin: 18
                    spacing: 8

                    Repeater {
                        model: win.modeNames
                        delegate: Rectangle {
                            required property int index
                            required property string modelData
                            property bool active: win.page === "work" && win.mode === index
                            Layout.preferredWidth: 130
                            Layout.preferredHeight: 36
                            radius: 8
                            color: active ? win.cAccent : win.cRaised
                            Text {
                                anchors.centerIn: parent
                                text: modelData
                                color: active ? "#06121B" : win.cText
                                font.pixelSize: 14
                                font.bold: active
                            }
                            TapHandler { onTapped: { win.mode = index; win.page = "work" } }
                        }
                    }

                    Item { Layout.fillWidth: true }

                    ComboBox {
                        id: provBox
                        Layout.preferredWidth: 190
                        model: win.providers
                        textRole: "title"
                        onActivated: {
                            win.provider = win.providers[currentIndex].id
                            win.reloadModels()
                        }
                        Component.onCompleted: {
                            for (var i = 0; i < win.providers.length; i++)
                                if (win.providers[i].id === win.provider) currentIndex = i
                        }
                    }
                    ComboBox {
                        id: modelBox
                        Layout.preferredWidth: 200
                        model: win.models
                        onActivated: {
                            win.model = currentText
                            backend.setSelection(win.provider, currentText)
                        }
                    }
                    Button { text: "Ключ API"; onClicked: keyPopup.open() }
                }
            }

            // --- Строка токенов
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 34
                color: win.cPanel
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 18
                    anchors.rightMargin: 18
                    Text {
                        Layout.fillWidth: true
                        text: win.usageLine()
                        color: win.cMuted
                        font.pixelSize: 12
                        elide: Text.ElideRight
                    }
                    Text {
                        text: "Обновить остаток"
                        color: win.cAccent
                        font.pixelSize: 12
                        TapHandler { onTapped: backend.loadBalance() }
                    }
                }
            }

            // --- Предупреждение
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: win.banner === "" ? 0 : bannerText.implicitHeight + 16
                visible: win.banner !== ""
                color: "#3A2A1E"
                Text {
                    id: bannerText
                    anchors.fill: parent
                    anchors.margins: 8
                    anchors.leftMargin: 18
                    text: win.banner
                    color: "#F2C99A"
                    font.pixelSize: 13
                    wrapMode: Text.Wrap
                }
            }

            // --- Содержимое
            StackLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                currentIndex: win.page === "work" ? 0 : (win.page === "Модель СТРИМ" ? 1 : 2)

                // 0: чат
                Item {
                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 18
                        spacing: 12

                        ListView {
                            id: chatView
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            clip: true
                            spacing: 10
                            model: chatModel
                            onCountChanged: Qt.callLater(function() { chatView.positionViewAtEnd() })

                            Text {
                                anchors.centerIn: parent
                                visible: chatModel.count === 0
                                width: Math.min(parent.width - 60, 460)
                                text: win.emptyHints[win.mode]
                                color: win.cMuted
                                font.pixelSize: 14
                                wrapMode: Text.Wrap
                                horizontalAlignment: Text.AlignHCenter
                            }

                            delegate: Item {
                                id: row
                                required property int index
                                required property string who
                                required property string msg
                                required property int expId
                                required property int outcome
                                width: chatView.width
                                height: bubble.height

                                Rectangle {
                                    id: bubble
                                    width: Math.min(row.width * 0.82, 760)
                                    x: row.who === "user" ? row.width - width : 0
                                    height: col.implicitHeight + 24
                                    radius: 10
                                    color: row.who === "user" ? win.cRaised : (row.who === "error" ? "#3A1F1F" : win.cPanel)
                                    border.width: 1
                                    border.color: win.cLine

                                    Column {
                                        id: col
                                        anchors.left: parent.left
                                        anchors.right: parent.right
                                        anchors.top: parent.top
                                        anchors.margins: 12
                                        spacing: 8

                                        TextEdit {
                                            width: parent.width
                                            readOnly: true
                                            selectByMouse: true
                                            wrapMode: TextEdit.Wrap
                                            textFormat: row.who === "assistant" ? TextEdit.MarkdownText : TextEdit.PlainText
                                            text: row.msg
                                            color: row.who === "error" ? "#F2A9A0" : win.cText
                                            font.pixelSize: 14
                                        }
                                        Row {
                                            spacing: 8
                                            visible: row.who === "assistant" && row.expId > 0
                                            Button {
                                                text: row.outcome === 1 ? "Сработало ✓" : "Сработало"
                                                enabled: row.outcome === 0
                                                onClicked: {
                                                    chatModel.setProperty(row.index, "outcome", 1)
                                                    backend.markOutcome(row.expId, true, "")
                                                }
                                            }
                                            Button {
                                                text: row.outcome === -1 ? "Не сработало ✓" : "Не сработало"
                                                enabled: row.outcome === 0
                                                onClicked: {
                                                    chatModel.setProperty(row.index, "outcome", -1)
                                                    backend.markOutcome(row.expId, false, "")
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        Text {
                            visible: win.busy
                            text: "СТРИМ думает…"
                            color: win.cMuted
                            font.pixelSize: 13
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 10

                            ScrollView {
                                Layout.fillWidth: true
                                Layout.preferredHeight: 84
                                TextArea {
                                    id: input
                                    placeholderText: "Сообщение. Ctrl+Enter - отправить"
                                    wrapMode: TextArea.Wrap
                                    color: win.cText
                                    placeholderTextColor: win.cMuted
                                    font.pixelSize: 14
                                    background: Rectangle { color: win.cPanel; radius: 8; border.color: win.cLine }
                                    Keys.onPressed: function(event) {
                                        if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter)
                                                && (event.modifiers & Qt.ControlModifier)) {
                                            win.sendMessage()
                                            event.accepted = true
                                        }
                                    }
                                }
                            }
                            ColumnLayout {
                                spacing: 8
                                Button { text: "Отправить"; enabled: !win.busy; onClicked: win.sendMessage() }
                                Button {
                                    text: "Новый диалог"
                                    onClicked: { chatModel.clear(); backend.clearChat() }
                                }
                            }
                        }
                    }
                }

                // 1: Модель СТРИМ
                Item {
                    Column {
                        anchors.left: parent.left
                        anchors.top: parent.top
                        anchors.margins: 28
                        spacing: 12
                        width: Math.min(parent.width - 56, 560)

                        Text { text: "Модель СТРИМ"; color: win.cText; font.pixelSize: 20; font.bold: true }
                        Text {
                            text: "Уровень " + (win.learn.level === undefined ? 0 : win.learn.level)
                                  + ": " + (win.learn.level_title ? win.learn.level_title : "сбор опыта")
                            color: win.cText
                            font.pixelSize: 15
                        }
                        Text {
                            text: "Записано обменов: " + (win.learn.total || 0)
                                  + "\nСработало: " + (win.learn.worked || 0)
                                  + "\nНе сработало: " + (win.learn.failed || 0)
                                  + "\nБез оценки: " + (win.learn.unrated || 0)
                            color: win.cMuted
                            font.pixelSize: 14
                            lineHeight: 1.3
                        }
                        Text {
                            width: parent.width
                            wrapMode: Text.Wrap
                            text: "Оценивайте ответы кнопками «Сработало» и «Не сработало». Из этого журнала будет учиться локальная модель: сначала поиск по опыту, затем дообучение."
                            color: win.cMuted
                            font.pixelSize: 13
                        }
                    }
                }

                // 2: остальные разделы
                Item {
                    Text {
                        anchors.centerIn: parent
                        width: Math.min(parent.width - 60, 420)
                        text: win.page + ": раздел появится на следующем этапе."
                        color: win.cMuted
                        font.pixelSize: 14
                        wrapMode: Text.Wrap
                        horizontalAlignment: Text.AlignHCenter
                    }
                }
            }
        }
    }

    // ===================== Ввод ключа =====================
    Popup {
        id: keyPopup
        modal: true
        focus: true
        anchors.centerIn: Overlay.overlay
        width: 460
        padding: 20
        background: Rectangle { color: win.cPanel; radius: 10; border.color: win.cLine }

        ColumnLayout {
            anchors.fill: parent
            spacing: 12

            Text { text: "Ключ API"; color: win.cText; font.pixelSize: 17; font.bold: true }
            Text {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: "Вставьте ключ авторизации GigaChat API (scope GIGACHAT_API_PERS) из личного кабинета. Он сохранится в диспетчере учётных данных Windows."
                color: win.cMuted
                font.pixelSize: 13
            }
            TextField {
                id: keyField
                Layout.fillWidth: true
                echoMode: TextInput.Password
                placeholderText: "Ключ авторизации"
                color: win.cText
                placeholderTextColor: win.cMuted
                background: Rectangle { color: win.cBg; radius: 6; border.color: win.cLine }
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                spacing: 8
                Button { text: "Отмена"; onClicked: { keyField.text = ""; keyPopup.close() } }
                Button {
                    text: "Сохранить"
                    enabled: keyField.text.trim() !== ""
                    onClicked: {
                        if (backend.saveKey(win.provider, keyField.text)) {
                            keyField.text = ""
                            keyPopup.close()
                            win.banner = ""
                            win.reloadModels()
                        } else {
                            win.banner = "Не удалось сохранить ключ в хранилище Windows."
                        }
                    }
                }
            }
        }
    }
}
