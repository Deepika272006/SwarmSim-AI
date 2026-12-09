(() => {
    const Camera = window.VirtualDroneCamera;
    const originalFPV = Camera.prototype.drawFPV;
    const originalSurvey = Camera.prototype.drawSurvey;
    const originalRender = Camera.prototype.render;

    Camera.prototype.drawFPV = function(e,n,z,heading,obstacles) {
        originalFPV.call(this,e,n,z,heading,obstacles);

        // Target overlays are restricted to survey mode
        // until perspective occlusion is implemented.
    };

    Camera.prototype.drawSurvey = function(e,n,z,obstacles) {
        originalSurvey.call(this,e,n,z,obstacles);

        const ctx=this.ctx;
        const w=this.canvas.width;
        const h=this.canvas.height;

        const scale=this.zoom*w/(
            2*Math.max(z,1)*Math.tan(Math.PI/6)
        );

        for(const target of window.SwarmTargets){
            const x=w/2+(target.east-e)*scale;
            const y=h/2-(target.north-n)*scale;

            const size=target.width*scale;

            if(x+size<0 || x-size>w ||
               y+size<0 || y-size>h)continue;

            ctx.fillStyle=target.color;

            if(target.type==="PERSON"){
                ctx.beginPath();
                ctx.arc(x,y-size*.6,size*.35,0,Math.PI*2);
                ctx.fill();

                ctx.fillRect(
                    x-size*.4,y-size*.2,
                    size*.8,size*1.4
                );
            }else if(target.type==="VEHICLE"){
                ctx.fillRect(
                    x-size/2,y-size,
                    size,size*2
                );
            }else{
                ctx.beginPath();
                ctx.ellipse(
                    x,y,size/2,size*.4,
                    0,0,Math.PI*2
                );
                ctx.fill();
            }
        }
    };

    Camera.prototype.drawThermal = function(drone) {
        const ctx=this.ctx;
        const w=this.canvas.width;
        const h=this.canvas.height;

        ctx.fillStyle="#080C24";
        ctx.fillRect(0,0,w,h);

        const scale=this.zoom*w/(
            2*Math.max(drone.altitude,1)*
            Math.tan(Math.PI/6)
        );

        for(const target of window.SwarmTargets){
            const x=w/2+
                (target.east-drone.east)*scale;

            const y=h/2-
                (target.north-drone.north)*scale;

            const radius=Math.max(
                3,target.width*scale/2
            );

            if(x+radius<0 || x-radius>w ||
               y+radius<0 || y-radius>h)continue;

            const gradient=ctx.createRadialGradient(
                x,y,0,x,y,radius
            );

            const hot=target.temperature>=80;
            const warm=target.temperature>=30;

            gradient.addColorStop(
                0,hot?"#FFFFFF":warm?"#FFFF66":"#2479BB"
            );

            gradient.addColorStop(
                .35,hot?"#FFFF00":warm?"#FF8800":"#153F90"
            );

            gradient.addColorStop(
                .7,warm?"#D00066":"#101C55"
            );

            gradient.addColorStop(1,"#080C2400");

            ctx.fillStyle=gradient;
            ctx.beginPath();
            ctx.arc(x,y,radius,0,Math.PI*2);
            ctx.fill();
        }
    };

    Camera.prototype.render = function(drone,env,missionId){
        if(this.mode!=="THERMAL"){
            originalRender.call(this,drone,env,missionId);
            return;
        }

        originalRender.call(this,drone,env,missionId);

        if(!drone||!this.metadata)return;

        this.drawThermal(drone);

        this.drawHUD(
            this.metadata.drone_id,
            drone.east,
            drone.north,
            drone.altitude,
            0,
            0
        );

        this.ctx.fillStyle="#080C24";
        this.ctx.fillRect(0,432,640,48);

        this.ctx.fillStyle="#FFB020";
        this.ctx.font="13px monospace";

        this.ctx.fillText(
            "SIMULATED THERMAL | NOT INFRARED SENSOR DATA",
            15,452
        );

        this.metadata.camera_type="THERMAL";
        this.metadata.source="SYNTHETIC_HEAT_MODEL";
    };
})();
