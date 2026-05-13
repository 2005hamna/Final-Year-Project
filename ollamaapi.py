import json
import requests

if __name__ == "__main__":
    number_of_questions = 3

    for _ in range(number_of_questions):
        question = input("question: ")

        data = {
            "model": "llama3.2:1b",          
            "messages": [{"role": "user", "content": question}],
            "stream": False
        }

        url = "http://localhost:11434/api/chat"
        response = requests.post(url, json=data)

        response_json = response.json()

        # Check if Ollama returned an error
        if "error" in response_json:
            print("Ollama Error:", response_json["error"])
            continue

        # Safely extract the message
        if "message" in response_json and "content" in response_json["message"]:
            ai_reply = response_json["message"]["content"]
            print("AI reply:", ai_reply)
        else:
            print("Unexpected response:", response_json)
