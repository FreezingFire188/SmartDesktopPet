// Global backend object for Python communication
let backend;

// PIXI Application
let app;
// Current Live2D Model
let currentModel;

// Motion Configuration
let motionConfig = (typeof MOTION_CONFIG !== 'undefined') ? MOTION_CONFIG : null;

// State
let currentState = "Idle";
let mouseX = 0;
let mouseY = 0;

// Initialize
function init() {
    // Check Config
    if (motionConfig) {
        console.log("Motion config loaded from JS file");
    } else {
        console.warn("Motion config missing!");
        motionConfig = { "default_file": "", "motions": [] };
    }

    // Initialize PIXI Application
    app = new PIXI.Application({
        view: document.getElementById('pet-canvas'),
        autoStart: true,
        backgroundAlpha: 0, // Transparent background
        resizeTo: window,
        antialias: true,
        backgroundColor: 0x000000, // Ensure base color is 0 for correct alpha blending
        preserveDrawingBuffer: true // CRITICAL: Allow readPixels to work reliably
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
    // window.addEventListener('click', (e) => {
    //    console.log(`[JS Debug] Global click at ${e.clientX}, ${e.clientY}`);
    //    if (backend) backend.log(`Global click at ${e.clientX}, ${e.clientY}`);
    // });
    
    // DEBUG: Canvas click listener
    // const canvas = document.getElementById('pet-canvas');
    // canvas.addEventListener('click', (e) => {
    //     console.log("[JS Debug] Canvas clicked");
    //     if (backend) backend.log("Canvas clicked");
    // });
}

function findMotionsByTag(tag) {
    if (!motionConfig || !motionConfig.motions) return [];
    
    // Filter motions that contain the tag
    const matches = motionConfig.motions.filter(motion => 
        motion.tags && motion.tags.includes(tag)
    );
    
    return matches;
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
        
        // Initial Login Motion
        console.log("Triggering Login motion...");
        setState("Login");

        // Setup random idle motion if no specific state
        model.on('hit', (hitAreas) => {
            // console.log("Hit Event Triggered:", hitAreas);
            // if (backend) backend.log("Hit Event Triggered: " + hitAreas.join(", "));

            // Prioritize specific areas
            // We loop through hitAreas and try to find a matching motion tag
            let matchingMotions = [];
            
            for (const area of hitAreas) {
                const motions = findMotionsByTag(area);
                if (motions.length > 0) {
                    matchingMotions = motions;
                    if (backend) backend.clicked(area);
                    break;
                }
            }

            if (matchingMotions.length > 0) {
                // Randomly select one motion from the matches
                const selected = matchingMotions[Math.floor(Math.random() * matchingMotions.length)];
                
                // console.log("Mapped hit area to motion file:", selected.file);
                // if (backend) backend.log(`Mapped hit to: ${selected.file} (${selected.description})`);
                
                playMotion(selected.file, selected.description);
            } else {
                 // Debug: Log unknown hit area
                 // if (backend) backend.log("Unknown hit area (no tag match): " + hitAreas.join(", "));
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

function checkPixelAlpha(x, y) {
    if (!app || !app.renderer) return;

    const gl = app.renderer.gl;
    const pixel = new Uint8Array(4);
    
    // Handle DPI/Resolution
    const resolution = app.renderer.resolution;
    const renderX = x * resolution;
    const renderY_raw = y * resolution;
    // WebGL (0,0) is bottom-left, window (0,0) is top-left
    const renderY = (app.renderer.height - renderY_raw); 
    
    // DEBUG: Force check log
    // console.log(`Raw: ${x},${y} -> Render: ${renderX},${renderY} (Canvas: ${app.renderer.width}x${app.renderer.height})`);

    // Ensure coordinates are within the viewport
    if (renderX < 0 || renderX >= app.renderer.width || renderY < 0 || renderY >= app.renderer.height) {
        if (backend) backend.updateHitState(false);
        return;
    }

    // Try-catch for readPixels just in case context is lost
    try {
        // Option B: Use Live2D HitTest if available (More robust)
        // But readPixels is generic. Let's stick to readPixels but debug it.
        
        // 确保 WebGL 上下文就绪
        if (gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE) {
            gl.readPixels(renderX, renderY, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixel);
            const alpha = pixel[3];
            const isHit = alpha > 0;
            
            // Only update if state changed to reduce traffic, BUT Python side handles dedup too.
            if (backend) backend.updateHitState(isHit);
        }
    } catch (e) {
        console.error("readPixels failed:", e);
    }
}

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

function playMotion(motionFile, description = "") {
    if (!currentModel) return;
    
    // console.log(`Attempting to play motion: ${motionFile} (${description})`);
    // if (backend) backend.log(`Attempting to play motion: ${motionFile} (${description})`);
    
    // We need to find which group this file belongs to, or play it directly if supported.
    // PIXI Live2D Display usually plays by group name and index.
    // So we need to reverse lookup: File -> Group + Index.
    
    let targetGroup = null;
    let targetIndex = 0;
    let found = false;

    const definitions = currentModel.internalModel.motionManager.definitions;
    
    for (const [group, motions] of Object.entries(definitions)) {
        if (found) break;
        motions.forEach((m, index) => {
             if (m.File === motionFile) {
                 targetGroup = group;
                 targetIndex = index;
                 found = true;
             }
        });
    }

    if (!found) {
        console.warn("Motion file not found in model definitions:", motionFile);
        if (backend) backend.log("WARNING: Motion file not found in definitions: " + motionFile);
        // Fallback?
        return;
    }

    try {
        // console.log(`Playing motion: Group=${targetGroup}, Index=${targetIndex}`);
        // if (backend) backend.log(`正在播放动作: ${targetGroup} #${targetIndex} (${description})`);
        
        currentModel.motion(targetGroup, targetIndex);
        
        // console.log("Motion command sent");
        // if (backend) backend.log("动作指令发送成功");
    } catch(e) {
        console.error("Error playing motion:", e);
        if (backend) backend.log("播放动作出错: " + e.message);
    }
}

function setState(state) {
    // console.log("State set to:", state);
    currentState = state;
    
    if (currentModel) {
        let motionFile = null;
        let description = "Default";
        
        // Use configuration to find motion
        const motions = findMotionsByTag(state);
        
        if (motions.length > 0) {
            // Randomly select one
            const selected = motions[Math.floor(Math.random() * motions.length)];
            motionFile = selected.file;
            description = selected.description;
        } else {
            // Fallback to default motion from config if available
            if (motionConfig && motionConfig.default_file) {
                motionFile = motionConfig.default_file;
                description = "Fallback Default";
            }
        }

        if (motionFile) {
            // if (backend) backend.log(`State '${state}' mapped to '${motionFile}' (${description})`);
            playMotion(motionFile, description);
            
            // If it's the login motion, revert to Idle after playback (simple timeout for now)
            if (state === "Login") {
                 setTimeout(() => {
                     if (currentState === "Login") setState("Idle");
                 }, 4000); // Approximate duration
            }
        } else {
             // if (backend) backend.log(`State '${state}' has no mapping and no default.`);
        }
    }
}

window.onload = init;
