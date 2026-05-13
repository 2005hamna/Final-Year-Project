# Requirements

#Before running the project, make sure the following are installed:

- Python 3.10 or later
- Ollama
- Flask
- flask-cors
- requests
- pillow

# Install the required Python packages with:

```bash
pip install flask flask-cors requests pillow
# make sure ollama is installed for this to run
ollama pull llama3.2:1b
ollama pull llava

# Run the app.py for the code to work and the backend fucntionality
python app.py

# once the server starts, enter thsi for the webpage to open
http://localhost:5000