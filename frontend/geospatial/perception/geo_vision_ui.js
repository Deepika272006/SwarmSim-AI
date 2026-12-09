(() => {
    "use strict";

    const source=viewer.scene.canvas;
    const host=source.parentElement;

    if(getComputedStyle(host).position==="static"){
        host.style.position="relative";
    }

    const overlay=document.createElement("canvas");

    Object.assign(overlay.style,{
        position:"absolute",
        pointerEvents:"none",
        zIndex:"5"
    });

    host.appendChild(overlay);

    const panel=document.createElement("section");

    Object.assign(panel.style,{
        background:"#1D2442",
        border:"1px solid #465579",
        borderRadius:"12px",
        padding:"16px",
        margin:"16px 0",
        color:"#F5F7FF"
    });

    panel.innerHTML=`
        <h3 style="color:#FFD229">
            Geographical Visual Intelligence
        </h3>

        <label>
            <input type="checkbox" id="geoDetect">
            Enable geographical detection
        </label>

        <p>
            <label>
                <input type="checkbox"
                       id="geoOverlay" checked>
                Show detection overlays
            </label>
        </p>

        <div id="geoCount"
             style="font-size:42px;color:#FFD229">
            0
        </div>

        <p>Candidate regions in current frame</p>

        <div id="geoClasses"></div>

        <p id="geoDetectionStatus">
            Detection disabled
        </p>

        <button id="geoExport">
            Export detection report
        </button>

        <button id="geoClear">
            Clear detection history
        </button>

        <p style="font-size:12px;color:#B8C4DF">
            Experimental RGB segmentation of
            geographical imagery. Not a trained AI
            detector or verified ground observation.
        </p>
    `;

    const refresh=document.getElementById("refresh");

    if(!refresh){
        console.error("Geo vision: refresh control missing");
        return;
    }

    refresh.insertAdjacentElement("afterend",panel);

    const $=id=>document.getElementById(id);

    let history=[];
    let regions=[];
    let lastScan=0;

    function draw(){
        const sr=source.getBoundingClientRect();
        const hr=host.getBoundingClientRect();

        overlay.style.left=(sr.left-hr.left)+"px";
        overlay.style.top=(sr.top-hr.top)+"px";
        overlay.style.width=sr.width+"px";
        overlay.style.height=sr.height+"px";

        overlay.width=source.width;
        overlay.height=source.height;

        const ctx=overlay.getContext("2d");

        if(!$("geoDetect").checked||
           !$("geoOverlay").checked)return;

        const w=overlay.width;
        const h=overlay.height;

        ctx.lineWidth=Math.max(2,w/500);
        ctx.font=`bold ${Math.max(12,w/85)}px Arial`;

        for(const r of regions){
            const x=r.x*w;
            const y=r.y*h;
            const rw=r.width*w;
            const rh=r.height*h;

            ctx.strokeStyle=r.color;
            ctx.strokeRect(x,y,rw,rh);

            const tw=ctx.measureText(r.label).width+10;
            const ty=Math.max(0,y-22);

            ctx.fillStyle=r.color;
            ctx.fillRect(x,ty,tw,22);

            ctx.fillStyle="#121735";
            ctx.fillText(r.label,x+5,ty+16);
        }
    }

    function scan(){
        if(!$("geoDetect").checked)return;

        const now=performance.now();

        if(now-lastScan<2000)return;
        lastScan=now;

        try{
            regions=window.SwarmGeoVision.detect(source);

            $("geoCount").textContent=regions.length;

            const counts={};

            for(const r of regions){
                counts[r.label]=(counts[r.label]||0)+1;
            }

            $("geoClasses").textContent=
                Object.entries(counts)
                .map(([k,v])=>`${k}: ${v}`)
                .join(" | ");

            $("geoDetectionStatus").textContent=
                "Experimental detection active";

            history.push({
                timestamp:new Date().toISOString(),
                method:"GEOGRAPHICAL_RGB_SEGMENTATION",
                selections:Array.from(
                    document.querySelectorAll("select")
                ).filter(s=>/mission|drone/i.test(s.id))
                 .map(s=>({control:s.id,value:s.value})),
                regions
            });

            if(history.length>200)history.shift();

            draw();

        }catch(error){
            regions=[];
            draw();

            $("geoDetectionStatus").textContent=
                "Detection unavailable: "+error.message;
        }
    }

    viewer.scene.postRender.addEventListener(scan);

    setInterval(()=>{
        if($("geoDetect").checked){
            viewer.scene.requestRender();
        }
    },2000);

    $("geoDetect").onchange=()=>{
        if(!$("geoDetect").checked){
            regions=[];
            $("geoCount").textContent="0";
            $("geoClasses").textContent="";
            $("geoDetectionStatus").textContent=
                "Detection disabled";
            draw();
        }else{
            lastScan=0;
            viewer.scene.requestRender();
        }
    };

    $("geoOverlay").onchange=draw;

    $("geoClear").onclick=()=>{
        history=[];
        $("geoDetectionStatus").textContent=
            "Detection history cleared";
    };

    $("geoExport").onclick=()=>{
        const blob=new Blob([
            JSON.stringify({
                method:"EXPERIMENTAL_RGB_SEGMENTATION",
                verified_objects:false,
                history
            },null,2)
        ],{type:"application/json"});

        const url=URL.createObjectURL(blob);
        const a=document.createElement("a");

        a.href=url;
        a.download="geographical_detection_report.json";
        a.click();

        setTimeout(()=>URL.revokeObjectURL(url),1000);
    };

    window.SwarmGeoVisionOverlay=overlay;

    console.log("Geographical Visual Intelligence ready");
})();
