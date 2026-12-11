(() => {
    const captureButton = [...document.querySelectorAll("button")]
        .find(b => b.textContent.trim() ===
            "Capture geographical image");

    if (!captureButton) {
        console.error("Capture button not found");
        return;
    }

    const panel = document.createElement("section");

    panel.innerHTML = `
        <h3>Media Capture</h3>

        <button id="geoPhoto">
            Capture image
        </button>

        <button id="geoStart">
            Start video recording
        </button>

        <button id="geoStop" disabled>
            Stop recording
        </button>

        <p id="geoStatus">Ready</p>

        <h3>Captured Media</h3>

        <div id="geoGallery">
            No captured media.
        </div>
    `;

    panel.style.cssText = `
        background:#111C30;
        border:1px solid #35496A;
        border-radius:8px;
        padding:15px;
        margin:15px 0;
        color:#F1F5F9;
    `;

    captureButton.insertAdjacentElement("afterend",panel);

    // Hide the original automatic-download button.
    captureButton.style.display = "none";

    const $ = id => document.getElementById(id);

    let recorder = null;
    let stream = null;
    let frameTimer = null;
    let clockTimer = null;
    let started = 0;
    let permanentContext = null;
    // SWARMSIM_PERMANENT_MEDIA
    let chunks = [];
    let bytes = 0;

    const recordingCanvas = document.createElement("canvas");
    const ctx = recordingCanvas.getContext("2d");

    function sourceCanvas() {
        const canvas = document.querySelector(
            ".cesium-widget canvas"
        );

        if (!canvas || !canvas.width || !canvas.height) {
            throw new Error("Camera is not ready");
        }

        return canvas;
    }

    function drawFrame() {
        const source = sourceCanvas();

        ctx.fillStyle = "#080D19";
        ctx.fillRect(
            0,0,
            recordingCanvas.width,
            recordingCanvas.height
        );

        ctx.drawImage(
            source,
            0,0,
            recordingCanvas.width,
            recordingCanvas.height
        );


        // GEOGRAPHICAL DETECTION COMPOSITOR
        const overlay = window.SwarmGeoVisionOverlay;
        const detection = document.getElementById("geoDetect");
        const showOverlay = document.getElementById("geoOverlay");

        if (
            overlay instanceof HTMLCanvasElement &&
            overlay.width > 0 &&
            overlay.height > 0 &&
            detection && detection.checked &&
            showOverlay && showOverlay.checked
        ) {
            ctx.drawImage(
                overlay,
                0, 0,
                recordingCanvas.width,
                recordingCanvas.height
            );
        }

        ctx.fillStyle = "rgba(0,0,0,0.65)";
        ctx.fillRect(
            0,
            recordingCanvas.height - 48,
            recordingCanvas.width,
            48
        );

        ctx.fillStyle = "#D4AF77";
        ctx.font = "bold 16px Arial";

        ctx.fillText(
            "SWARMSIM AI | GEOGRAPHICAL SIMULATION",
            12,
            recordingCanvas.height - 27
        );

        ctx.fillStyle = "#FFFFFF";
        ctx.font = "12px Arial";

        ctx.fillText(
            "Satellite imagery | Not live drone footage",
            12,
            recordingCanvas.height - 10
        );
    }

    function prepareCanvas() {
        const source = sourceCanvas();

        const scale = Math.min(
            1,
            1280 / source.width,
            720 / source.height
        );

        recordingCanvas.width =
            Math.max(2,Math.floor(source.width * scale));

        recordingCanvas.height =
            Math.max(2,Math.floor(source.height * scale));

        drawFrame();
    }

    function addMedia(blob,type,duration) {
        const gallery = $("geoGallery");

        if (!gallery.children.length) {
            gallery.textContent = "";
        }

        const url = URL.createObjectURL(blob);

        const item = document.createElement("div");

        item.style.cssText = `
            padding:12px;
            margin:12px 0;
            background:#080D19;
            border:1px solid #35496A;
            border-radius:6px;
        `;

        const media = document.createElement(
            type === "video" ? "video" : "img"
        );

        media.src = url;
        media.style.width = "100%";

        if (type === "video") {
            media.controls = true;
            media.playsInline = true;
            media.preload = "metadata";
        }

        const info = document.createElement("p");

        info.textContent =
            (type === "video"
                ? "Video | Recorded for " + duration + " s"
                : "Captured image")
            + " | "
            + (blob.size / 1024 / 1024).toFixed(2)
            + " MB";

        const download = document.createElement("a");

        download.href = url;

        download.download =
            "SwarmSim_" + Date.now() +
            (type === "video" ? ".webm" : ".png");

        download.textContent =
            type === "video"
                ? "Download video"
                : "Download image";

        download.style.cssText = `
            display:block;
            background:#D4AF77;
            color:#080D19;
            padding:12px;
            text-align:center;
            font-weight:bold;
            text-decoration:none;
            border-radius:5px;
            margin:10px 0;
        `;

        const remove = document.createElement("button");

        remove.textContent = "Delete media";

        remove.onclick = () => {
            if (type === "video") media.pause();

            media.removeAttribute("src");
            URL.revokeObjectURL(url);
            item.remove();

            if (!gallery.children.length) {
                gallery.textContent = "No captured media.";
            }
        };

        item.append(media,info,download,remove);
        gallery.prepend(item);

        while (gallery.children.length > 5) {
            gallery.lastElementChild
                .querySelector("button").click();
        }
    }

    function cleanup() {
        clearInterval(frameTimer);
        clearInterval(clockTimer);

        if (stream) {
            stream.getTracks().forEach(t => t.stop());
        }

        stream = null;

        $("geoStart").disabled = false;
        $("geoStop").disabled = true;
        $("geoPhoto").disabled = false;
    }

    function stopRecording() {
        if (recorder &&
            recorder.state === "recording") {

            $("geoStop").disabled = true;

            $("geoStatus").textContent =
                "Processing video...";

            clearInterval(frameTimer);
            clearInterval(clockTimer);

            recorder.stop();
        }
    }

    $("geoPhoto").onclick = () => {
        try {
            prepareCanvas();

            const photoContext =
                SwarmMedia.selection("geographical");

            recordingCanvas.toBlob(blob => {
                if (!blob) {
                    $("geoStatus").textContent =
                        "Image capture failed";
                    return;
                }

                addMedia(blob,"image",0);

                $("geoStatus").textContent =
                    "Image saved to gallery";

                SwarmMedia.persist(
                    blob,
                    {...photoContext, duration: 0},
                    "geoStatus"
                );
            },"image/png");

        } catch(error) {
            $("geoStatus").textContent = error.message;
        }
    };

    $("geoStart").onclick = () => {
        try {
            if (!window.MediaRecorder ||
                !recordingCanvas.captureStream) {
                throw new Error(
                    "Recording unsupported in this browser"
                );
            }

            prepareCanvas();

            stream = recordingCanvas.captureStream(25);

            const mimeType = [
                "video/webm;codecs=vp8",
                "video/webm"
            ].find(t => MediaRecorder.isTypeSupported(t));

            if (!mimeType) {
                throw new Error("WebM unsupported");
            }

            recorder = new MediaRecorder(stream,{
                mimeType,
                videoBitsPerSecond: 2000000
            });

            chunks = [];
            bytes = 0;

            recorder.ondataavailable = event => {
                if (event.data.size) {
                    chunks.push(event.data);
                    bytes += event.data.size;
                }

                if (bytes >= 50 * 1024 * 1024) {
                    stopRecording();
                }
            };

            recorder.onstop = () => {
                const duration = Math.round(
                    (Date.now() - started) / 1000
                );

                const blob = new Blob(chunks,{
                    type: recorder.mimeType
                });

                if (blob.size) {
                    addMedia(blob,"video",duration);

                    $("geoStatus").textContent =
                        "Video ready. Download from gallery.";

                    SwarmMedia.persist(
                        blob,
                        {...permanentContext, duration},
                        "geoStatus"
                    );
                } else {
                    $("geoStatus").textContent =
                        "No video data captured";
                }

                chunks = [];
                cleanup();
            };

            recorder.onerror = () => {
                cleanup();

                $("geoStatus").textContent =
                    "Recording failed";
            };

            permanentContext =
                SwarmMedia.selection("geographical");

            started = Date.now();

            recorder.start(500);

            $("geoStart").disabled = true;
            $("geoStop").disabled = false;
            $("geoPhoto").disabled = true;

            frameTimer = setInterval(() => {
                try {
                    drawFrame();
                } catch(error) {
                    stopRecording();
                }
            },40);

            clockTimer = setInterval(() => {
                const seconds = Math.floor(
                    (Date.now() - started) / 1000
                );

                $("geoStatus").textContent =
                    "Recording: " +
                    String(Math.floor(seconds / 60))
                        .padStart(2,"0") +
                    ":" +
                    String(seconds % 60)
                        .padStart(2,"0");

                if (seconds >= 120) {
                    stopRecording();
                }
            },1000);

            $("geoStatus").textContent =
                "Recording: 00:00";

        } catch(error) {
            cleanup();

            $("geoStatus").textContent = error.message;
        }
    };

    $("geoStop").onclick = stopRecording;

    window.addEventListener("pagehide",() => {
        stopRecording();
        cleanup();
    });
})();
