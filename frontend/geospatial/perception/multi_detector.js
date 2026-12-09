(() => {
    const Vision=window.SwarmVision;
    const originalDetect=Vision.prototype.detect;

    function mergeRegions(regions,gap=6){
        const result=regions.map(r=>({...r}));

        let changed=true;

        while(changed){
            changed=false;

            outer:
            for(let i=0;i<result.length;i++){
                for(let j=i+1;j<result.length;j++){
                    const a=result[i];
                    const b=result[j];

                    if(a.label!==b.label)continue;

                    const close=
                        a.x<=b.x+b.width+gap &&
                        b.x<=a.x+a.width+gap &&
                        a.y<=b.y+b.height+gap &&
                        b.y<=a.y+a.height+gap;

                    if(!close)continue;

                    const x=Math.min(a.x,b.x);
                    const y=Math.min(a.y,b.y);

                    a.width=Math.max(
                        a.x+a.width,b.x+b.width
                    )-x;

                    a.height=Math.max(
                        a.y+a.height,b.y+b.height
                    )-y;

                    a.x=x;
                    a.y=y;
                    a.pixel_count+=b.pixel_count;
                    a.fill_ratio=null;

                    result.splice(j,1);

                    changed=true;
                    break outer;
                }
            }
        }

        return result;
    }

    Vision.prototype.detect=function(canvas){
        const mode=document.getElementById(
            "cameraMode"
        )?.value;

        const rules=mode==="THERMAL"
            ? [
                ["HEAT SIGNATURE",
                    (r,g,b)=>r>220&&g>110&&b<120]
              ]
            : [
                ["PERSON CANDIDATE",
                    (r,g,b)=>r>230&&g<35&&b>160],
                ["VEHICLE CANDIDATE",
                    (r,g,b)=>r<30&&g>50&&g<120&&b>230],
                ["FIRE CANDIDATE",
                    (r,g,b)=>r>230&&g>35&&g<100&&b<30],
                ["FLOOD CANDIDATE",
                    (r,g,b)=>r<30&&g>190&&b>210]
              ];

        const previousClassifier=this.classify;

        let all=[];

        try{
            if(mode!=="THERMAL"){
                all=mergeRegions(
                    originalDetect.call(this,canvas),8
                );
            }

            for(const [label,classifier] of rules){
                this.classify=classifier;

                const regions=originalDetect.call(
                    this,canvas
                ).map(d=>({
                    ...d,
                    label,
                    method:"SYNTHETIC_RGB_SEGMENTATION"
                }));

                all.push(...mergeRegions(regions,4));
            }
        }finally{
            this.classify=previousClassifier;
        }

        this.detections=all;
        return all;
    };
})();
