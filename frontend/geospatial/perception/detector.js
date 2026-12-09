class SwarmVision {
    constructor() {
        this.enabled = false;
        this.history = [];
        this.detections = [];
        this.lastScan = 0;
    }

    classify(r, g, b) {
        // Detect neutral grey building surfaces.
        const maximum = Math.max(r,g,b);
        const minimum = Math.min(r,g,b);

        return (
            maximum-minimum < 23 &&
            r >= 110 && r <= 205 &&
            g >= 110 && g <= 205 &&
            b >= 105 && b <= 205
        );
    }

    detect(canvas) {
        const ctx = canvas.getContext("2d");
        const w = canvas.width;
        const h = canvas.height;

        const image = ctx.getImageData(0,0,w,h);
        const pixels = image.data;

        const step = 2;
        const cols = Math.floor(w/step);
        const rows = Math.floor(h/step);

        const mask = new Uint8Array(cols*rows);
        const visited = new Uint8Array(cols*rows);

        // Exclude the camera information overlays.
        for(let y=34;y<rows-25;y++){
            for(let x=0;x<cols;x++){
                const index =
                    ((y*step)*w+x*step)*4;

                if(this.classify(
                    pixels[index],
                    pixels[index+1],
                    pixels[index+2]
                )){
                    mask[y*cols+x]=1;
                }
            }
        }

        const detections=[];

        // Connected-component image segmentation.
        for(let y=34;y<rows-25;y++){
            for(let x=0;x<cols;x++){
                const start=y*cols+x;

                if(!mask[start]||visited[start])
                    continue;

                const queue=[start];
                visited[start]=1;

                let head=0;
                let minX=x,maxX=x;
                let minY=y,maxY=y;
                let count=0;

                while(head<queue.length){
                    const current=queue[head++];
                    const cx=current%cols;
                    const cy=Math.floor(current/cols);

                    count++;

                    minX=Math.min(minX,cx);
                    maxX=Math.max(maxX,cx);
                    minY=Math.min(minY,cy);
                    maxY=Math.max(maxY,cy);

                    const neighbors=[
                        [cx-1,cy],
                        [cx+1,cy],
                        [cx,cy-1],
                        [cx,cy+1]
                    ];

                    for(const [nx,ny] of neighbors){
                        if(nx<0||nx>=cols||
                           ny<0||ny>=rows)continue;

                        const next=ny*cols+nx;

                        if(mask[next]&&!visited[next]){
                            visited[next]=1;
                            queue.push(next);
                        }
                    }
                }

                const width=(maxX-minX+1)*step;
                const height=(maxY-minY+1)*step;

                if(count<100||width<18||height<18)
                    continue;

                const fillRatio=count/
                    ((maxX-minX+1)*(maxY-minY+1));

                if(fillRatio<0.25)continue;

                detections.push({
                    label:"BUILDING CANDIDATE",
                    x:minX*step,
                    y:minY*step,
                    width,
                    height,
                    pixel_count:count*step*step,
                    fill_ratio:Number(
                        fillRatio.toFixed(3)
                    ),
                    method:"RGB_CONNECTED_COMPONENTS"
                });
            }
        }

        this.detections=detections
            .sort((a,b)=>
                b.pixel_count-a.pixel_count
            )
            .slice(0,20);

        return this.detections;
    }

    draw(canvas,detections) {
        const ctx=canvas.getContext("2d");

        ctx.save();
        ctx.lineWidth=2;
        ctx.font="bold 12px monospace";

        for(const d of detections){
            ctx.strokeStyle="#39FF85";

            ctx.strokeRect(
                d.x,d.y,d.width,d.height
            );

            const label=d.label;
            const width=ctx.measureText(label).width+12;
            const y=Math.max(65,d.y-20);

            ctx.fillStyle="#39FF85";
            ctx.fillRect(d.x,y,width,20);

            ctx.fillStyle="#10291B";
            ctx.fillText(label,d.x+6,y+14);
        }

        ctx.restore();
    }

    analyse(canvas,metadata) {
        if(!this.enabled||!metadata){
            this.detections=[];
            return [];
        }

        const detections=this.detect(canvas);
        this.draw(canvas,detections);

        const now=Date.now();

        if(detections.length&&
           now-this.lastScan>=2000){

            this.lastScan=now;

            this.history.unshift({
                timestamp:new Date().toISOString(),
                mission_id:metadata.mission_id,
                drone_id:metadata.drone_id,
                camera_type:metadata.camera_type,
                drone_east:metadata.east,
                drone_north:metadata.north,
                drone_altitude:metadata.altitude,
                detections:detections.map(d=>({...d}))
            });

            this.history=this.history.slice(0,200);
        }

        return detections;
    }
}

window.SwarmVision=SwarmVision;
