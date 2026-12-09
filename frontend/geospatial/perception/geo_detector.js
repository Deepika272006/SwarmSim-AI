(() => {
    "use strict";

    const rules = [
        {
            label: "VEGETATION",
            color: "#65E69B",
            match: (r,g,b) =>
                g > r*1.12 && g > b*1.15 && g > 45
        },
        {
            label: "WATER CANDIDATE",
            color: "#38BDF8",
            match: (r,g,b) =>
                b > r*1.25 && b > g*1.08 && b > 45
        },
        {
            label: "BUILT SURFACE CANDIDATE",
            color: "#FFD229",
            match: (r,g,b) =>
                Math.max(r,g,b)-Math.min(r,g,b)<25 &&
                (r+g+b)/3>135 &&
                (r+g+b)/3<235
        }
    ];

    window.SwarmGeoVision = {
        detect(source) {
            const w = 320;
            const h = Math.max(1,Math.round(
                w*source.height/source.width
            ));

            const canvas = document.createElement("canvas");
            canvas.width=w;
            canvas.height=h;

            const ctx=canvas.getContext("2d",{
                willReadFrequently:true
            });

            ctx.drawImage(source,0,0,w,h);

            const pixels=ctx.getImageData(0,0,w,h).data;
            const mask=new Uint8Array(w*h);

            for(let i=0;i<w*h;i++){
                const p=i*4;
                if(pixels[p+3]<200)continue;

                for(let k=0;k<rules.length;k++){
                    if(rules[k].match(
                        pixels[p],
                        pixels[p+1],
                        pixels[p+2]
                    )){
                        mask[i]=k+1;
                        break;
                    }
                }
            }

            const regions=[];
            const visited=new Uint8Array(w*h);

            for(let i=0;i<mask.length;i++){
                if(!mask[i]||visited[i])continue;

                const type=mask[i];
                const queue=[i];
                visited[i]=1;

                let minX=w,minY=h,maxX=0,maxY=0;
                let count=0;

                for(let j=0;j<queue.length;j++){
                    const p=queue[j];
                    const x=p%w;
                    const y=Math.floor(p/w);

                    count++;
                    minX=Math.min(minX,x);
                    minY=Math.min(minY,y);
                    maxX=Math.max(maxX,x);
                    maxY=Math.max(maxY,y);

                    const neighbors=[];

                    if(x>0)neighbors.push(p-1);
                    if(x<w-1)neighbors.push(p+1);
                    if(y>0)neighbors.push(p-w);
                    if(y<h-1)neighbors.push(p+w);

                    for(const n of neighbors){
                        if(!visited[n]&&mask[n]===type){
                            visited[n]=1;
                            queue.push(n);
                        }
                    }
                }

                const rw=maxX-minX+1;
                const rh=maxY-minY+1;

                if(count<45||rw<6||rh<6)continue;
                if(count/(rw*rh)<0.20)continue;

                regions.push({
                    label:rules[type-1].label,
                    color:rules[type-1].color,
                    x:minX/w,
                    y:minY/h,
                    width:rw/w,
                    height:rh/h,
                    pixels:count
                });
            }

            return regions.sort(
                (a,b)=>b.pixels-a.pixels
            ).slice(0,40);
        }
    };
})();
