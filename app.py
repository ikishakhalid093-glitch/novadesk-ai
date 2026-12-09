from flask import Flask, render_template, request, jsonify
import assistant

app = Flask(__name__)


class WebBridge:
    """Catches replies from assistant.py so Flask can send them to the webpage."""
    def __init__(self):
        self.messages = []

    def clear(self):
        self.messages = []

    def post_message(self, sender, text):
        if sender == "Assistant":
            self.messages.append(text)

    def post_status(self, status_text):
        pass

    def show_alarm_banner(self, text):
        self.messages.append(f"⏰ {text}")

    def hide_alarm_banner(self):
        pass

    def hide_temporarily(self, hide=True):
        pass

    def ask_choice(self, top_matches, label):
        # If multiple files match, automatically pick the first one in web mode
        return top_matches[0] if top_matches else None


# Attach our WebBridge to assistant.py
bridge = WebBridge()
assistant._ui_app = bridge


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/ask", methods=["POST"])
def ask():
    data = request.get_json()
    user_command = data.get("command", "").strip()

    if not user_command:
        return jsonify({"reply": "Please type or say a command."})

    bridge.clear()
    assistant.run_query(user_command)

    reply = "\n".join(bridge.messages) if bridge.messages else "Done!"
    return jsonify({"reply": reply})


if __name__ == "__main__":
    app.run(debug=True, use_reloader=False)