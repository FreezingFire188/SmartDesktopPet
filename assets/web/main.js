// Global backend object for Python communication
let backend;

// PIXI Application
let app;
// Current Live2D Model
let currentModel;

// State
let currentState = "Idle";
let mouseX = 0;
let mouseY = 0;

// Initialize
function init() {
    // Initialize PIXI Application
    app = new PIXI.Application({
        view: document.getElementById('pet-canvas'),
        autoStart: true,
        backgroundAlpha: 0, // Transparent background
        resizeTo: window,
        antialias: true
    });

    // Handle resizing
    window.addEventListener('resize', () => {
        app.resize();
        if (currentModel) {
            updateModelLayout();
        }
    });
    
    // Setup QWebChannel
    if (typeof qt !== 'undefined') {
        new QWebChannel(qt.webChannelTransport, function (channel) {
            backend = channel.objects.backend;
            console.log("Connected to Python backend");
            
            // Notify backend we are ready
            backend.on_web_ready(); 
        });
    } else {
        console.warn("Qt WebChannel not found. Running in standalone mode?");
        // For testing without python
        // loadModel('../live2d/aierdeliqi_5/aierdeliqi_5.model3.json');
    }

    // DEBUG: Global click listener
    window.addEventListener('click', (e) => {
        console.log(`[JS Debug] Global click at ${e.clientX}, ${e.clientY}`);
        if (backend) backend.log(`Global click at ${e.clientX}, ${e.clientY}`);
    });
    
    // DEBUG: Canvas click listener
    const canvas = document.getElementById('pet-canvas');
    canvas.addEventListener('click', (e) => {
         console.log("[JS Debug] Canvas clicked");
         if (backend) backend.log("Canvas clicked");
    });
}

async function loadModel(modelPath) {
    console.log("Loading model from:", modelPath);
    
    try {
        // Remove existing model if any
        if (currentModel) {
            app.stage.removeChild(currentModel);
            currentModel.destroy();
        }

        // Load the model
        // PIXI.live2d.Live2DModel.from(url)
        const model = await PIXI.live2d.Live2DModel.from(modelPath);
        
        currentModel = model;
        app.stage.addChild(model);
        
        // Initial Layout
        updateModelLayout();
        
        // Enable hit testing
        model.interactive = true;
        
        // DEBUG: Render hit areas
        // const hitAreaFrames = new PIXI.live2d.HitAreaFrames();
        // model.addChild(hitAreaFrames);
        
        // Log available motions
        console.log("Motions:", model.internalModel.motionManager.definitions);
        
        // Setup random idle motion if no specific state
        model.on('hit', (hitAreas) => {
            console.log("Hit Event Triggered:", hitAreas);
            if (backend) backend.log("Hit Event Triggered: " + hitAreas.join(", "));

            if (hitAreas.includes('TouchHead')) {
                playMotion('TapTouchHead');
                if (backend) backend.clicked('Head');
            } else if (hitAreas.includes('TouchSpecial')) {
                playMotion('TapTouchSpecial');
                if (backend) backend.clicked('Body');
            } else if (hitAreas.includes('cat3_frontleg_r')) {
                playMotion('Tapcat3_frontleg_r');
                if (backend) backend.clicked('Leg');
            } else {
                 // Debug: Log unknown hit area
                 if (backend) backend.log("Unknown hit area: " + hitAreas.join(", "));
            }
        });

        console.log("Model loaded successfully");

    } catch (e) {
        console.error("Failed to load model:", e);
        if (backend) backend.log("Failed to load model: " + e.message);
    }
}

function updateModelLayout() {
    if (!currentModel) return;
    
    // Scale model to fit window but keep aspect ratio
    // We want the model to be large enough
    const scaleX = window.innerWidth / currentModel.width;
    const scaleY = window.innerHeight / currentModel.height;
    
    // Use the smaller scale to fit, or larger to fill? 
    // Usually fit height is better for standing characters
    let scale = Math.min(scaleX, scaleY) * 0.9; 
    
    // Limit max scale to avoid pixelation if window is huge
    // currentModel.scale.set(scale);
    
    // Center the model
    currentModel.x = window.innerWidth * 0.5;
    currentModel.y = window.innerHeight * 0.5;
    
    // Set anchor to center
    currentModel.anchor.set(0.5, 0.5);
    
    // Adjust scale to fit window tightly (Maximize size)
    // Priority: Fit Height first (since characters are usually tall)
    currentModel.height = window.innerHeight;
    currentModel.scale.x = currentModel.scale.y; // Keep aspect ratio
    
    // If width exceeds window width, scale down to fit width
    if (currentModel.width > window.innerWidth) {
        currentModel.width = window.innerWidth;
        currentModel.scale.y = currentModel.scale.x;
    }
}

// ==========================================
// Exposed API to Python
// ==========================================

function setMousePos(x, y) {
    mouseX = x;
    mouseY = y;
    
    if (currentModel) {
        // Focus requires coordinates relative to the model center usually, 
        // or we can use the interaction manager.
        // But pixi-live2d-display's focus() method is handy.
        // It takes x, y in world space (screen space in our case).
        currentModel.focus(x, y);
    }
}

function playMotion(motionGroup) {
    if (!currentModel) return;
    
    console.log("Attempting to play motion:", motionGroup);
    if (backend) backend.log("Attempting to play motion: " + motionGroup);
    
    // Check if motion group exists
    if (!currentModel.internalModel.motionManager.definitions[motionGroup]) {
        console.warn("Motion group not found in definitions:", motionGroup);
        if (backend) backend.log("WARNING: Motion group not found: " + motionGroup);
        // List available motions for debugging
        const available = Object.keys(currentModel.internalModel.motionManager.definitions);
        if (backend) backend.log("Available motions: " + available.join(", "));
        return;
    }

    try {
        currentModel.motion(motionGroup);
        console.log("Motion command sent");
        if (backend) backend.log("Motion command sent successfully");
    } catch(e) {
        console.error("Error playing motion:", e);
        if (backend) backend.log("Error playing motion: " + e.message);
    }
}

function setState(state) {
    console.log("State set to:", state);
    currentState = state;
    
    if (currentModel) {
        // Map state to motion group
        // 'Idle', 'Listening', 'Thinking', 'Speaking'
        
        let motionGroup = "Idle";
        
        switch(state) {
            case "Idle":
                motionGroup = "Idle";
                break;
            case "Listening":
                // Listening action (e.g., perk ears or lean forward)
                // If not available, use a specific interaction motion
                motionGroup = "Tapcat3_frontleg_r"; 
                break;
            case "Thinking":
                // Thinking action
                motionGroup = "TapTouchHead"; 
                break;
            case "Speaking":
                // Speaking action
                // Note: Lip sync is handled separately via parameters usually, 
                // but we can also play a generic talk motion.
                motionGroup = "TapTouchSpecial"; 
                break;
            // Emotion Mappings
            case "Happy":
            case "[Happy]":
                motionGroup = "TapTouchHead";
                break;
            case "Sad":
            case "[Sad]":
                motionGroup = "Idle"; // Or specific if available
                break;
            case "Angry":
            case "[Angry]":
                motionGroup = "TapTouchSpecial";
                break;
            case "Surprised":
            case "[Surprised]":
                motionGroup = "Tapcat3_frontleg_r";
                break;
            default:
                // If it's a known motion group, try to use it directly
                // This allows flexible control from Python
                if (state.startsWith("Tap") || state.startsWith("Idle")) {
                    motionGroup = state;
                } else {
                    motionGroup = "Idle";
                }
        }
        
        playMotion(motionGroup);
    }
}

window.onload = init;
