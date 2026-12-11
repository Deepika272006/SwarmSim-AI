class VirtualDroneCamera {
    constructor(canvas) {
        this.canvas = canvas;
        this.ctx = canvas.getContext("2d");
        canvas.width = 640;
        canvas.height = 480;

        this.metadata = null;
        this.mode = "FPV";
        this.heading = 0;
        this.previous = new Map();

        // CAMERA_V3_UPGRADE
        this.zoom = 1;
        this.gimbalYaw = 0;
        this.gimbalPitch = 12;
        this.battery = null;
        this.profile = "legacy";
        this.groundTexture = this.createGroundTexture();
    }

    palette() {
        return ({urban:["#777b78","#a4a5a0","#555b58","#b4b9bd",12], rural:["#85984e","#a9b875","#596e36","#b66e43",4], forest:["#46663b","#718c51","#29462c","#396d36",9], coastal:["#c4b58a","#e0d2a7","#9e936e","#d4e1db",5], mountain:["#8b887b","#b2afa0","#66685d","#77766e",5], disaster:["#82796a","#a99a86","#62594e","#917b69",3]})[this.profile] || ["#758653","#9BAA78","#526C40","#A5AAA5",6];
    }

    createGroundTexture() {
        const tile = document.createElement("canvas");
        tile.width = 256;
        tile.height = 256;

        const ctx = tile.getContext("2d");
        ctx.fillStyle = this.palette()[0];
        ctx.fillRect(0,0,256,256);

        let seed = 42;

        const random = () => {
            seed = (1664525*seed+1013904223)>>>0;
            return seed/4294967296;
        };

        for(let i=0;i<9000;i++){
            const x=random()*256;
            const y=random()*256;

            ctx.fillStyle = random()>0.5
                ? "rgba(180,195,125,0.15)"
                : "rgba(35,65,25,0.12)";

            ctx.fillRect(
                x,y,1+random()*3,1+random()*3
            );
        }

        return tile;
    }

    setMode(mode) {
        this.mode = mode;
        this.metadata = null;
    }

    render(drone, environment = {}, missionId = null) {
        const ctx = this.ctx;
        const w = this.canvas.width;
        const h = this.canvas.height;

        this.metadata = null;

        ctx.fillStyle = "#202827";
        ctx.fillRect(0, 0, w, h);

        if (!drone) {
            ctx.fillStyle = "white";
            ctx.font = "18px Arial";
            ctx.fillText("Waiting for telemetry", 20, 40);
            return;
        }

        const rawId = drone.drone_id ?? drone.id;

        if (rawId == null) return;

        const id = String(rawId).startsWith("D")
            ? String(rawId)
            : `D${String(rawId).padStart(2,"0")}`;

        const e = Number(drone.east);
        const n = Number(drone.north);
        const z = Number(drone.altitude);

        if (![e,n,z].every(Number.isFinite)) return;

        this.battery = Number.isFinite(drone.battery)
            ? drone.battery : null;

        const key = `${missionId}:${id}`;
        const old = this.previous.get(key);

        let heading = old?.heading ?? 0;

        if (old) {
            const de = e-old.e;
            const dn = n-old.n;

            if (Math.hypot(de,dn) > 0.05) {
                heading = Math.atan2(de,dn);
            }
        }

        this.previous.set(key,{e,n,heading});

        const obstacles = (
            Array.isArray(environment.obstacles)
            ? environment.obstacles : []
        ).filter(o =>
            [
                o.north_min,
                o.north_max,
                o.east_min,
                o.east_max
            ].every(Number.isFinite)
        );

        const profile = typeof environment.profile === "string" ? environment.profile : "legacy";
        if (profile !== this.profile) {
            this.profile = profile;
            this.groundTexture = this.createGroundTexture();
        }
        if (this.mode === "SURVEY") {
            this.drawSurvey(e,n,z,obstacles);
        } else {
            this.drawFPV(
                e,n,z,
                heading+this.gimbalYaw*Math.PI/180,
                obstacles
            );
        }

        this.drawHUD(id,e,n,z,heading,obstacles.length);

        this.metadata = {
            mission_id: missionId,
            drone_id: id,
            timestamp: new Date().toISOString(),
            east: e,
            north: n,
            altitude: z,
            estimated_heading_deg:
                (heading*180/Math.PI+360)%360,
            camera_type: this.mode,
            source: "SYNTHETIC_TELEMETRY_RENDERER",
            width: w,
            height: h,
            environment_obstacles: obstacles.length,
            environment_profile: this.profile,
            environment_source:
                environment.source ?? "unknown",
            geographical_geometry_available:
                environment.geographical_available === true,
            geometry_type:
                environment.source === "OpenStreetMap"
                    ? "MAPPED_BUILDING_BOUNDING_BOXES"
                    : "PROCEDURAL_SIMULATION",
            visual_obstacle_height_m: this.palette()[4],
            battery_percent: this.battery,
            camera_zoom: this.zoom,
            gimbal_yaw_deg: this.gimbalYaw,
            gimbal_pitch_deg: this.gimbalPitch
        };
    }

    drawSurvey(e,n,z,obstacles) {
        const ctx = this.ctx;
        const w = this.canvas.width;
        const h = this.canvas.height;

        const scale = this.zoom*w / (
            2*Math.max(z,1)*Math.tan(Math.PI/6)
        );

        const project = (x,y) => [
            w/2+(x-e)*scale,
            h/2-(y-n)*scale
        ];

        ctx.fillStyle = ctx.createPattern(
            this.groundTexture,"repeat"
        ) || "#788B55";
        ctx.fillRect(0,0,w,h);

        const extent = Math.max(w,h)/scale;

        ctx.strokeStyle = "#ffffff20";

        for (
            let x=Math.floor((e-extent)/2)*2;
            x<=e+extent;
            x+=2
        ) {
            const p=project(x,n);
            ctx.beginPath();
            ctx.moveTo(p[0],0);
            ctx.lineTo(p[0],h);
            ctx.stroke();
        }

        for (
            let y=Math.floor((n-extent)/2)*2;
            y<=n+extent;
            y+=2
        ) {
            const p=project(e,y);
            ctx.beginPath();
            ctx.moveTo(0,p[1]);
            ctx.lineTo(w,p[1]);
            ctx.stroke();
        }

        for (const o of obstacles) {
            const a=project(o.east_min,o.north_max);
            const b=project(o.east_max,o.north_min);

            const width=b[0]-a[0];
            const height=b[1]-a[1];

            ctx.fillStyle="#26332B55";
            ctx.fillRect(a[0]+8,a[1]+8,width,height);

            ctx.fillStyle=this.palette()[3];
            ctx.fillRect(a[0],a[1],width,height);

            ctx.strokeStyle="#525B55";
            ctx.strokeRect(a[0],a[1],width,height);

            if (["forest","mountain","disaster"].includes(this.profile)) {
                ctx.fillStyle="#ffffff22";
                ctx.beginPath();
                ctx.ellipse(a[0]+width/2,a[1]+height/2,width*.35,height*.35,0,0,Math.PI*2);
                ctx.fill();
                continue;
            }
            // Procedural rooftop detail.
            ctx.save();
            ctx.beginPath();
            ctx.rect(a[0],a[1],width,height);
            ctx.clip();

            ctx.strokeStyle="#737C76";
            ctx.lineWidth=1;

            const spacing=Math.max(8,scale);

            for(let x=a[0];x<b[0];x+=spacing){
                ctx.beginPath();
                ctx.moveTo(x,a[1]);
                ctx.lineTo(x,b[1]);
                ctx.stroke();
            }

            ctx.fillStyle="#666E68";
            ctx.fillRect(
                a[0]+width*.35,
                a[1]+height*.35,
                width*.3,height*.3
            );

            ctx.restore();

            ctx.fillStyle="#26332B";
            ctx.font="12px monospace";
            ctx.fillText(o.name,a[0]+4,a[1]+15);
        }
    }

    drawFPV(e,n,z,heading,obstacles) {
        const ctx=this.ctx;
        const w=this.canvas.width;
        const h=this.canvas.height;

        const sky=ctx.createLinearGradient(0,0,0,h*.5);
        sky.addColorStop(0,"#659DBD");
        sky.addColorStop(1,"#E2EBE5");

        ctx.fillStyle=sky;
        ctx.fillRect(0,0,w,h);

        const ground=ctx.createLinearGradient(
            0,h*.45,0,h
        );

        ground.addColorStop(0,this.palette()[1]);
        ground.addColorStop(1,this.palette()[2]);

        ctx.fillStyle=ground;
        const horizon = Math.max(
            0,Math.min(h,
                h/2-focalForHorizon(
                    this.zoom,w,this.gimbalPitch
                )
            )
        );

        function focalForHorizon(zoom,width,pitch){
            return zoom*width/(2*Math.tan(Math.PI/6))
                *Math.tan(pitch*Math.PI/180);
        }

        ctx.fillRect(0,horizon,w,h-horizon);

        ctx.save();
        ctx.globalAlpha=.18;
        ctx.fillStyle=ctx.createPattern(
            this.groundTexture,"repeat"
        );
        ctx.fillRect(0,horizon,w,h-horizon);
        ctx.restore();

        const focal=this.zoom*w/(2*Math.tan(Math.PI/6));
        const cameraZ=Math.max(z,0.2);
        const pitch=this.gimbalPitch*Math.PI/180;

        const project=(x,y,height)=>{
            const de=x-e;
            const dn=y-n;
            const dz=height-cameraZ;

            const right=
                de*Math.cos(heading)-
                dn*Math.sin(heading);

            const forward=
                de*Math.sin(heading)+
                dn*Math.cos(heading);

            const depth=
                forward*Math.cos(pitch)-
                dz*Math.sin(pitch);

            const up=
                forward*Math.sin(pitch)+
                dz*Math.cos(pitch);

            if(depth<=0.5)return null;

            return {
                x:w/2+focal*right/depth,
                y:h/2-focal*up/depth,
                depth
            };
        };

        // Ground grid provides a perspective reference.
        ctx.strokeStyle="#ffffff22";
        ctx.lineWidth=1;

        const line=(a,b)=>{
            if(!a||!b)return;
            ctx.beginPath();
            ctx.moveTo(a.x,a.y);
            ctx.lineTo(b.x,b.y);
            ctx.stroke();
        };

        for(let x=-50;x<=150;x+=10){
            for(let y=-50;y<150;y+=10){
                line(
                    project(x,y,0),
                    project(x,y+10,0)
                );
            }
        }

        for(let y=-50;y<=150;y+=10){
            for(let x=-50;x<150;x+=10){
                line(
                    project(x,y,0),
                    project(x+10,y,0)
                );
            }
        }

        const faces=[];

        for(const o of obstacles){
            const x1=o.east_min;
            const x2=o.east_max;
            const y1=o.north_min;
            const y2=o.north_max;

            // Visual height only: backend supplies footprints.
            const height=this.palette()[4];

            const vertices=[
                [x1,y1,0],[x2,y1,0],
                [x2,y2,0],[x1,y2,0],
                [x1,y1,height],[x2,y1,height],
                [x2,y2,height],[x1,y2,height]
            ].map(v=>project(...v));

            const sides=[
                [[0,1,5,4],"#9B9C95"],
                [[1,2,6,5],"#747D77"],
                [[2,3,7,6],"#929A94"],
                [[3,0,4,7],"#818B84"],
                [[4,5,6,7],"#C5C8BF"]
            ];

            for(const [faceIndex,[indices,color]] of sides.entries()){
                const points=indices.map(i=>vertices[i]);

                if(points.some(p=>!p))continue;

                faces.push({
                    points,
                    color: this.profile === "legacy" ? color : (faceIndex===4 ? this.palette()[3] : this.palette()[2]),
                    faceIndex,
                    depth:points.reduce(
                        (s,p)=>s+p.depth,0
                    )/points.length
                });
            }
        }

        faces.sort((a,b)=>b.depth-a.depth);

        for(const face of faces){
            ctx.beginPath();

            face.points.forEach((p,i)=>{
                if(i===0)ctx.moveTo(p.x,p.y);
                else ctx.lineTo(p.x,p.y);
            });

            ctx.closePath();
            ctx.fillStyle=face.color;
            ctx.fill();
            ctx.strokeStyle="#47534B";
            ctx.stroke();

            if (!["forest","mountain","disaster"].includes(this.profile)) this.decorateFace(face);
        }
    }

    decorateFace(face) {
        const ctx=this.ctx;
        const p=face.points;

        if(p.length!==4)return;

        const point=(u,v)=>({
            x:(1-v)*((1-u)*p[0].x+u*p[1].x)
                +v*((1-u)*p[3].x+u*p[2].x),
            y:(1-v)*((1-u)*p[0].y+u*p[1].y)
                +v*((1-u)*p[3].y+u*p[2].y)
        });

        const quad=(u,v,w,h,color)=>{
            const vertices=[
                point(u,v),
                point(u+w,v),
                point(u+w,v+h),
                point(u,v+h)
            ];

            ctx.beginPath();

            vertices.forEach((q,i)=>{
                if(i===0)ctx.moveTo(q.x,q.y);
                else ctx.lineTo(q.x,q.y);
            });

            ctx.closePath();
            ctx.fillStyle=color;
            ctx.fill();
        };

        ctx.save();

        ctx.beginPath();
        p.forEach((q,i)=>{
            if(i===0)ctx.moveTo(q.x,q.y);
            else ctx.lineTo(q.x,q.y);
        });
        ctx.closePath();
        ctx.clip();

        if(face.faceIndex===4){
            // Decorative rooftop panels.
            for(let u=.1;u<.9;u+=.2){
                quad(u,.15,.12,.65,"#858E89");
            }
        }else{
            // Wall bands and perspective windows.
            quad(0,.48,1,.025,"#626C65");
            quad(0,.94,1,.04,"#D2D4CC");

            for(let row=0;row<2;row++){
                for(let col=0;col<4;col++){
                    const u=.08+col*.23;
                    const v=.14+row*.45;

                    quad(u,v,.15,.22,"#4B5653");
                    quad(
                        u+.012,v+.015,.126,.19,
                        "#64858F"
                    );
                    quad(
                        u+.07,v+.015,.012,.19,
                        "#B4C7C6"
                    );
                }
            }
        }

        ctx.restore();
    }

    drawHUD(id,e,n,z,heading,count) {
        const ctx=this.ctx;
        const w=this.canvas.width;
        const h=this.canvas.height;

        ctx.strokeStyle="#FFFFFF";
        ctx.lineWidth=1;

        ctx.beginPath();
        ctx.moveTo(w/2-18,h/2);
        ctx.lineTo(w/2+18,h/2);
        ctx.moveTo(w/2,h/2-18);
        ctx.lineTo(w/2,h/2+18);
        ctx.stroke();

        ctx.fillStyle="#000000AA";
        ctx.fillRect(0,0,w,65);
        ctx.fillRect(0,h-48,w,48);

        ctx.fillStyle="#FF7548";
        ctx.font="bold 15px monospace";
        ctx.fillText(
            `${id} | ${this.mode} CAMERA`,15,23
        );

        ctx.fillStyle="white";
        ctx.font="13px monospace";

        ctx.fillText(
            `ALT ${z.toFixed(2)} m`,15,45
        );

        ctx.fillText(
            `E ${e.toFixed(2)} N ${n.toFixed(2)}`,
            210,45
        );

        ctx.fillText(
            "SYNTHETIC RGB | 640 x 480",
            15,h-28
        );

        const batteryText=this.battery===null
            ? "BAT N/A"
            : `BAT ${this.battery.toFixed(1)}%`;

        ctx.fillText(batteryText,w-135,23);
        ctx.fillText(
            `ZOOM ${this.zoom.toFixed(1)}x`,
            w-135,h-28
        );

        ctx.fillText(
            `${this.profile.toUpperCase()} | OBSTACLES: ${count}`,
            15,h-10
        );

        ctx.fillText(
            `HDG ${((heading*180/Math.PI+360)%360).toFixed(0)}`,
            w-100,h-10
        );
    }

    capture() {
        if(!this.metadata){
            throw new Error("No valid camera frame");
        }

        return {
            image:this.canvas.toDataURL("image/png"),
            metadata:{...this.metadata}
        };
    }
}

window.VirtualDroneCamera=VirtualDroneCamera;
