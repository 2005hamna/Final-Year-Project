// Backend API URL
const backendUrl = "http://localhost:5000/chat";


const chatForm = document.getElementById('chat-form');
const userInput = document.getElementById('user-input');
const chatMessages = document.getElementById('chat-messages');
const loadingIndicator = document.getElementById('loading');
const sendButton = document.getElementById('send-button');
const imageUpload = document.getElementById('image-upload');
const fileNameDisplay = document.getElementById('file-name');


let pendingImage = null;



function scrollToBottom() {
    chatMessages.scrollTop = chatMessages.scrollHeight;
}


function fileToBase64(file) {
    return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result);
        reader.onerror = error => reject(error);
        reader.readAsDataURL(file);
    });
}

//Displays a message bubble in the chat UI/
function displayMessage(text, sender, sources = [], imageUrl = null) {
    const messageWrapper = document.createElement('div');
    messageWrapper.className = `flex mb-4 ${sender === 'user' ? 'justify-end' : 'justify-start'}`;

    const messageBubble = document.createElement('div');
    messageBubble.className = `p-4 max-w-xl shadow-lg transition duration-300 ${sender === 'user' ? 'user-message' : 'gemini-message'}`;
    messageBubble.style.whiteSpace = 'pre-wrap';

    // Add Image (if present)
    if (imageUrl) {
        const imgElement = document.createElement('img');
        imgElement.src = imageUrl;
        imgElement.className = 'w-full max-h-48 object-cover rounded-lg mb-3 border border-amber-200';
        messageBubble.appendChild(imgElement);
    }
    
    // Add Text Content with basic formatting
    let formattedText = text.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>'); // Bold
    formattedText = formattedText.replace(/\*(.*?)\*/g, '<em>$1</em>'); // Italics
    formattedText = formattedText.replace(/`(.*?)`/g, '<code class="bg-gray-200 px-1 rounded">$1</code>'); // Code

    const textNode = document.createElement('div');
    textNode.innerHTML = formattedText;
    messageBubble.appendChild(textNode);

    // Add Sources (if present)
    if (sender === 'barry' && sources.length > 0) {
        const sourceContainer = document.createElement('div');
        sourceContainer.className = 'citation mt-2 w-full text-xs text-gray-500 pt-2 border-t border-amber-200';
        sourceContainer.innerHTML = '<strong>Sources:</strong> ' + sources.map((s, index) =>
            `<a href="${s.uri}" target="_blank" rel="noopener noreferrer">${index + 1}</a>`
        ).join(', ');
        messageBubble.appendChild(sourceContainer);
    }

    messageWrapper.appendChild(messageBubble);
    chatMessages.appendChild(messageWrapper);
    scrollToBottom();
}

function displayInitialMessage() {
    const welcomeText = "Hello! I'm Barry's Bee Helper, powered by Ollama. I'm ready to answer your questions on **apiculture, flowers, climate, and sustainable farming**. How can I help you today?";
    displayMessage(welcomeText, 'barry');
}

// Main API Function

async function sendToBackend(message, imageBase64 = null) {
    try {
        const payload = {
            message: message
        };
        
        if (imageBase64) {
            payload.image = imageBase64;
        }

        const response = await fetch(backendUrl, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });

        if (!response.ok) {
            const errorData = await response.json();
            throw new Error(errorData.error || `HTTP error! status: ${response.status}`);
        }

        const result = await response.json();
        return {
            text: result.reply || "I couldn't generate a response.",
            sources: result.sources || []
        };

    } catch (error) {
        console.error("Backend Error:", error);
        
        if (error.message.includes('Failed to fetch')) {
            return {
                text: "⚠️ Can't connect to Barry's brain! Make sure the Flask server is running:\n\n1. Open a terminal\n2. Run: python app.py\n3. Try sending your message again",
                sources: []
            };
        }
        
        return {
            text: `Error: ${error.message}`,
            sources: []
        };
    }
}

// --- Event Listeners ---

// Handle file selection
imageUpload.addEventListener('change', (e) => {
    const file = e.target.files[0];
    if (file) {
        pendingImage = file;
        fileNameDisplay.textContent = `Attached: ${file.name}`;
        fileNameDisplay.classList.remove('hidden');
    } else {
        pendingImage = null;
        fileNameDisplay.classList.add('hidden');
        fileNameDisplay.textContent = '';
    }
});

// Handle form submission
chatForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const query = userInput.value.trim();

    if (query === "" && !pendingImage) return;

    // Show loading
    loadingIndicator.classList.remove('hidden');
    sendButton.disabled = true;
    userInput.disabled = true;

    let base64Image = null;
    let imageUrl = null;

    // Process image if attached
    if (pendingImage) {
        try {
            base64Image = await fileToBase64(pendingImage);
            imageUrl = URL.createObjectURL(pendingImage);
        } catch (error) {
            displayMessage("❌ Error: Could not process image file.", 'barry');
            loadingIndicator.classList.add('hidden');
            sendButton.disabled = false;
            userInput.disabled = false;
            return;
        }
    }
    
    // Display user message
    displayMessage(query || "📷 [Image uploaded]", 'user', [], imageUrl);

    // Clear input
    userInput.value = '';
    if (pendingImage) {
        imageUpload.value = '';
        pendingImage = null;
        fileNameDisplay.classList.add('hidden');
        fileNameDisplay.textContent = '';
    }

    // Send to backend
    const { text, sources } = await sendToBackend(query, base64Image);

    // Display AI response
    displayMessage(text, 'barry', sources);

    // Cleanup
    if (imageUrl) URL.revokeObjectURL(imageUrl);
    loadingIndicator.classList.add('hidden');
    sendButton.disabled = false;
    userInput.disabled = false;
    userInput.focus();
});

// Initialize on page load
window.onload = () => {
    userInput.focus();
    displayInitialMessage();
};

// 1. Select the "+ New Chat" button
const newChatBtn = document.querySelector('aside button');

// 2. Define what happens when it's clicked
newChatBtn.addEventListener('click', () => {
    // Clear the chat message area
    chatMessages.innerHTML = "";

    // Reset the welcome message from Barry
    displayInitialMessage();

    // Pick a new random bee fact for the top card
    if (typeof showNewFact === "function") {
        showNewFact();
    }

    // Ensure we are looking at the chat and not the weather page
    chatContainer.classList.remove('hidden');
    if (weatherContainer) {
        weatherContainer.classList.add('hidden');
    }

    // Scroll to the top and focus the input
    userInput.value = "";
    userInput.focus();
    
    console.log("New chat started!");
});


document.addEventListener('DOMContentLoaded', () => {
    // UI Elements
    const authModal = document.getElementById('auth-modal');
    const openBtn = document.getElementById('open-auth-modal');
    const closeBtn = document.getElementById('close-modal');
    const loginView = document.getElementById('login-view');
    const signupView = document.getElementById('signup-view');
    const authError = document.getElementById('auth-error');
    
    const loggedOutIcon = document.getElementById('open-auth-modal');
    const loggedInIcon = document.getElementById('logged-in-profile');

    // --- MODAL TOGGLES ---
    openBtn.onclick = () => {
        authModal.classList.remove('hidden');
        authError.classList.add('hidden');
    };

    closeBtn.onclick = () => {
        authModal.classList.add('hidden');
    };

    document.getElementById('go-to-signup').onclick = () => {
        loginView.classList.add('hidden');
        signupView.classList.remove('hidden');
        authError.classList.add('hidden');
    };

    document.getElementById('go-to-login').onclick = () => {
        signupView.classList.add('hidden');
        loginView.classList.remove('hidden');
        authError.classList.add('hidden');
    };

    // --- LOGIC FUNCTIONS ---
    function showError(msg, isSuccess = false) {
        authError.textContent = msg;
        authError.className = `text-xs mt-4 text-center ${isSuccess ? 'text-green-600' : 'text-red-500'}`;
        authError.classList.remove('hidden');
    }
    // --- Password hashing helpers using Web Crypto API ---

function generateSalt(length = 16) {
    const array = new Uint8Array(length);
    crypto.getRandomValues(array);
    return Array.from(array, byte => byte.toString(16).padStart(2, '0')).join('');
}

async function hashPassword(password, salt) {
    const encoder = new TextEncoder();
    const data = encoder.encode(password + salt);
    const hashBuffer = await crypto.subtle.digest('SHA-256', data);
    const hashArray = Array.from(new Uint8Array(hashBuffer));
    return hashArray.map(byte => byte.toString(16).padStart(2, '0')).join('');
}

 // Sign Up Action
document.getElementById('signup-exec').onclick = async () => {
    const u = document.getElementById('signup-user').value.trim();
    const p = document.getElementById('signup-pass').value.trim();

    if (!u || !p) return showError("Fill the fields, honey!");

    let users = JSON.parse(localStorage.getItem('bee_users') || '[]');

    if (users.find(user => user.user === u)) {
        showError("That name is taken!");
        return;
    }

    const salt = generateSalt();
    const hashedPassword = await hashPassword(p, salt);

    users.push({
        user: u,
        passHash: hashedPassword,
        salt: salt
    });

    localStorage.setItem('bee_users', JSON.stringify(users));

    signupView.classList.add('hidden');
    loginView.classList.remove('hidden');
    showError("Account created! Now login.", true);
};

    // Login Action
document.getElementById('login-exec').onclick = async () => {
    const u = document.getElementById('login-user').value.trim();
    const p = document.getElementById('login-pass').value.trim();

    const users = JSON.parse(localStorage.getItem('bee_users') || '[]');
    const foundUser = users.find(user => user.user === u);

    if (!foundUser) {
        showError("Invalid buzz-word or user!");
        return;
    }

    const hashedInput = await hashPassword(p, foundUser.salt);

    if (hashedInput === foundUser.passHash) {
        document.getElementById('display-username').textContent = foundUser.user;
        document.getElementById('user-initial').textContent = foundUser.user[0].toUpperCase();

        loggedOutIcon.classList.add('hidden');
        loggedInIcon.classList.remove('hidden');
        authModal.classList.add('hidden');
    } else {
        showError("Invalid buzz-word or user!");
    }
};

    // Logout
    document.getElementById('logout-btn').onclick = () => {
        loggedOutIcon.classList.remove('hidden');
        loggedInIcon.classList.add('hidden');
    };
});

const sidebar = document.getElementById('sidebar');
const toggleBtn = document.getElementById('toggle-sidebar');

// Start closed
sidebar.classList.add('w-0');
sidebar.classList.remove('w-64');

toggleBtn.addEventListener('click', () => {
  sidebar.classList.toggle('w-0');
  sidebar.classList.toggle('w-64');
});

// --- UK city coordinates (add more as needed) ---
const UK_CITIES = {
  "London":       { lat: 51.5074, lon: -0.1278 },
  "Manchester":   { lat: 53.4808, lon: -2.2426 },
  "Birmingham":   { lat: 52.4862, lon: -1.8904 },
  "Edinburgh":    { lat: 55.9533, lon: -3.1883 },
  "Cardiff":      { lat: 51.4816, lon: -3.1791 },
  "Belfast":      { lat: 54.5973, lon: -5.9301 },
  "Glasgow":      { lat: 55.8642, lon: -4.2518 },
  "Leeds":        { lat: 53.8008, lon: -1.5491 },
  "Bristol":      { lat: 51.4545, lon: -2.5879 },
  "Liverpool":    { lat: 53.4084, lon: -2.9916 },
  "Sheffield":    { lat: 53.3811, lon: -1.4701 },
  "Newcastle":    { lat: 54.9783, lon: -1.6178 },
  "Nottingham":   { lat: 52.9548, lon: -1.1581 },
  "Brighton":     { lat: 50.8225, lon: -0.1372 },
  "Oxford":       { lat: 51.7520, lon: -1.2577 },
  "Cambridge":    { lat: 52.2053, lon: 0.1218  },
  "Exeter":       { lat: 50.7184, lon: -3.5339 },
  "York":         { lat: 53.9600, lon: -1.0873 },
  "Norwich":      { lat: 52.6309, lon: 1.2974  },
  "Plymouth":     { lat: 50.3755, lon: -4.1427 },
};
 
// --- WMO weather code → description + emoji ---
function describeWeather(code) {
  const map = {
    0:  ["Clear sky", "☀️"],
    1:  ["Mainly clear", "🌤️"],
    2:  ["Partly cloudy", "⛅"],
    3:  ["Overcast", "☁️"],
    45: ["Foggy", "🌫️"],
    48: ["Icy fog", "🌫️"],
    51: ["Light drizzle", "🌦️"],
    53: ["Drizzle", "🌦️"],
    55: ["Heavy drizzle", "🌧️"],
    61: ["Light rain", "🌧️"],
    63: ["Rain", "🌧️"],
    65: ["Heavy rain", "🌧️"],
    71: ["Light snow", "🌨️"],
    73: ["Snow", "❄️"],
    75: ["Heavy snow", "❄️"],
    80: ["Rain showers", "🌦️"],
    81: ["Heavy showers", "🌧️"],
    95: ["Thunderstorm", "⛈️"],
    99: ["Thunderstorm w/ hail", "⛈️"],
  };
  return map[code] || ["Unknown", "🌡️"];
}
 
// --- Bee activity tip based on weather ---
function beeTip(code, tempC) {
  if (tempC < 10) return "🐝 Too cold for bees to fly — they'll stay in the hive today.";
  if (code >= 95) return "⛈️ Bees won't fly in a thunderstorm — keep hives closed.";
  if (code >= 61) return "🌧️ Rain keeps bees grounded — a good day to inspect hive records.";
  if (code >= 51) return "🌦️ Light drizzle may slow foraging — bees will be cautious.";
  if (code <= 1 && tempC >= 15) return "☀️ Perfect bee weather! Expect high foraging activity.";
  if (code <= 3 && tempC >= 12) return "⛅ Good conditions — bees will be actively foraging.";
  return "🌤️ Bees will manage — moderate activity expected.";
}
 
// --- Day name helper ---
function dayName(dateStr, i) {
  if (i === 0) return "Today";
  if (i === 1) return "Tomorrow";
  return new Date(dateStr).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" });
}
 
// --- Main fetch + render function ---
async function loadWeather(cityName) {
  const city = UK_CITIES[cityName];
  if (!city) return;
 
  const panel = document.getElementById("weather-panel");
  panel.innerHTML = `<div class="weather-loading">🐝 Fetching forecast for ${cityName}...</div>`;
 
  try {
    const url = `https://api.open-meteo.com/v1/forecast?latitude=${city.lat}&longitude=${city.lon}`
      + `&daily=weathercode,temperature_2m_max,temperature_2m_min,precipitation_sum,windspeed_10m_max`
      + `&current_weather=true&timezone=Europe%2FLondon&forecast_days=7`;
 
    const res  = await fetch(url);
    const data = await res.json();
    const cw   = data.current_weather;
    const d    = data.daily;
 
    const [curDesc, curEmoji] = describeWeather(cw.weathercode);
 
    // Build daily forecast cards
    const cards = d.time.map((date, i) => {
      const [desc, emoji] = describeWeather(d.weathercode[i]);
      return `
        <div class="wday-card">
          <div class="wday-name">${dayName(date, i)}</div>
          <div class="wday-emoji">${emoji}</div>
          <div class="wday-desc">${desc}</div>
          <div class="wday-temps">
            <span class="wtemp-hi">${Math.round(d.temperature_2m_max[i])}°</span>
            <span class="wtemp-lo">${Math.round(d.temperature_2m_min[i])}°</span>
          </div>
          <div class="wday-rain">🌧 ${d.precipitation_sum[i].toFixed(1)} mm</div>
          <div class="wday-wind">💨 ${Math.round(d.windspeed_10m_max[i])} km/h</div>
        </div>`;
    }).join("");
 
    panel.innerHTML = `
      <div class="weather-header">
        <div class="weather-city-row">
          <span class="weather-city-name">📍 ${cityName}</span>
          <select id="city-switcher" class="city-switcher">
            ${Object.keys(UK_CITIES).map(c =>
              `<option value="${c}" ${c === cityName ? "selected" : ""}>${c}</option>`
            ).join("")}
          </select>
        </div>
        <div class="weather-now">
          <span class="weather-now-emoji">${curEmoji}</span>
          <div class="weather-now-info">
            <div class="weather-now-temp">${Math.round(cw.temperature)}°C</div>
            <div class="weather-now-desc">${curDesc} · Wind ${Math.round(cw.windspeed)} km/h</div>
          </div>
        </div>
        <div class="weather-bee-tip">${beeTip(cw.weathercode, cw.temperature)}</div>
      </div>
      <div class="wday-grid">${cards}</div>
      <div class="weather-footer">Data from <a href="https://open-meteo.com" target="_blank">Open-Meteo</a> · UK only</div>
    `;
 
    // City switcher listener
    document.getElementById("city-switcher").addEventListener("change", (e) => {
      loadWeather(e.target.value);
    });
 
  } catch (err) {
    panel.innerHTML = `<div class="weather-error">⚠️ Could not load weather. Please try again.</div>`;
  }
}
 
// Wire up the sidebar "Weather Check" link to show the weather panel and hide the chat UI
document.addEventListener("DOMContentLoaded", () => {
  const weatherLink = document.getElementById("weather-link");
  if (!weatherLink) return;
 
  weatherLink.addEventListener("click", () => {
    // Hide chat UI, show weather panel
    document.getElementById("chat-messages").style.display  = "none";
    document.getElementById("chat-form").style.display      = "none";
    document.getElementById("fact-card").style.display      = "none";
 
    let panel = document.getElementById("weather-panel");
    if (!panel) {
      panel = document.createElement("div");
      panel.id = "weather-panel";
      document.getElementById("main-content").querySelector(".chat-container").appendChild(panel);
    }
    panel.style.display = "block";
    loadWeather("London"); // default city
  });
 
  // Optional: "+ New Chat" button restores the chat view
  const newChatBtn = document.querySelector("aside button");
  if (newChatBtn) {
    newChatBtn.addEventListener("click", () => {
      const panel = document.getElementById("weather-panel");
      if (panel) panel.style.display = "none";
      document.getElementById("chat-messages").style.display  = "";
      document.getElementById("chat-form").style.display      = "";
    });
  }
});

// 1. Get Elements
const labTrigger = document.getElementById('garden-lab-trigger');
const plannerOverlay = document.getElementById('garden-planner-overlay');
const closePlanner = document.getElementById('close-planner');
const generateBtn = document.getElementById('generate-garden');
const resultArea = document.getElementById('garden-result');
const plantList = document.getElementById('plant-list');

// 2. Open and Close
labTrigger.addEventListener('click', () => {
    plannerOverlay.classList.remove('hidden');
});

closePlanner.addEventListener('click', () => {
    plannerOverlay.classList.add('hidden');
    resultArea.classList.add('hidden'); // Reset for next time
});

// 3. Plant Data
const beeRecipes = {
  "full-sun-garden": ["Lavender (Nectar rich)", "Sunflowers (Pollen heavy)", "Coneflowers", "Borage"],
  "full-sun-pot": ["Thyme (Bees love the tiny flowers)", "Marigolds", "Zinnias", "Chives"],
  "shade-garden": ["Foxgloves (Bee favorites)", "Hellebores (Early food)", "Bleeding Hearts"],
  "shade-pot": ["Fuchsia", "Begonias", "Lemon Balm"]
};

// 4. Generate Function
generateBtn.addEventListener('click', () => {
  const sun = document.getElementById('select-sun').value;
  const space = document.getElementById('select-space').value;
  const key = `${sun}-${space}`;
  
  const plants = beeRecipes[key];
  
  plantList.innerHTML = ""; // Clear old ones
  plants.forEach(plant => {
    const li = document.createElement('li');
    li.textContent = plant;
    plantList.appendChild(li);
  });

  resultArea.classList.remove('hidden');
  generateBtn.textContent = "Try Another Mix! 🔄";
});

(function () {
  emailjs.init({
    publicKey: "g20MZjbrwCPrDGcV3"
  });
})();

document.getElementById('contact-tab-btn').addEventListener('click', () => {
  openContactModal();
});

function openContactModal() {
  document.getElementById('contact-modal').style.display = 'flex';
}

function closeContactModal() {
  document.getElementById('contact-modal').style.display = 'none';
}

function submitContact() {
  const name = document.getElementById('contact-name').value.trim();
  const email = document.getElementById('contact-email').value.trim();
  const subject = document.getElementById('contact-subject').value.trim();
  const message = document.getElementById('contact-message').value.trim();
  const status = document.getElementById('contact-status');

  if (!name || !email || !subject || !message) {
    status.style.display = 'block';
    status.style.color = '#dc2626';
    status.textContent = 'Please fill in all fields.';
    return;
  }

  emailjs.send('service_m25ni9f', 'template_nr912ld', {
    from_name: name,
    from_email: email,
    subject: subject,
    message: message
  }).then(() => {
    status.style.display = 'block';
    status.style.color = '#16a34a';
    status.textContent = 'Message sent successfully.';
    document.getElementById('contact-name').value = '';
    document.getElementById('contact-email').value = '';
    document.getElementById('contact-subject').value = '';
    document.getElementById('contact-message').value = '';
  }).catch((error) => {
    console.error('EmailJS error:', error);
    status.style.display = 'block';
    status.style.color = '#dc2626';
    status.textContent = 'Failed to send message.';
  });
}