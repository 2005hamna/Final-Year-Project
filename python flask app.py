@app.route('/analyze', methods=['POST'])
def analyze_image():
    file = request.files.get('file')
    if not file:
        return jsonify({"error": "Please upload a photo of a bee or plant!"}), 400
    
    # Save the file temporarily
    temp_path = "temp_upload.jpg"
    file.save(temp_path)
    
    # RUN YOUR PROTOCOL LOGIC
    # plant = identify_plant(temp_path)
    # bee = identify_bee(temp_path)
    
    return jsonify({
        "bee": "Buff-tailed Bumblebee",
        "plant": "Lavender",
        "environment": "Nests underground, often in old rodent burrows."
    })