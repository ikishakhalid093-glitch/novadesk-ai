async function sendCommand() {
    const input = document.getElementById("user-input");
    const command = input.value.trim();
    if (!command) return;

    const chatBox = document.getElementById("chat-box");
    chatBox.innerHTML += `<p class="user-msg"><strong>You:</strong> ${command}</p>`;
    input.value = "";
    chatBox.scrollTop = chatBox.scrollHeight;

    const response = await fetch("/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ command: command })
    });

    const data = await response.json();
    chatBox.innerHTML += `<p class="bot-msg"><strong>NovaDesk:</strong> ${data.reply}</p>`;
    chatBox.scrollTop = chatBox.scrollHeight;
}

// Press Enter key to send
document.getElementById("user-input").addEventListener("keypress", function (event) {
    if (event.key === "Enter") {
        sendCommand();
    }
});

// Microphone (Voice Input)
function startListening() {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
        alert("Your browser does not support voice input. Please use Chrome or Edge.");
        return;
    }

    const recognition = new SpeechRecognition();
    const micBtn = document.getElementById("mic-btn");

    recognition.lang = "en-US";
    recognition.start();
    micBtn.textContent = "🔴";

    recognition.onresult = function (event) {
        const transcript = event.results[0][0].transcript;
        document.getElementById("user-input").value = transcript;
        sendCommand();
    };

    recognition.onend = function () {
        micBtn.textContent = "🎤";
    };
}