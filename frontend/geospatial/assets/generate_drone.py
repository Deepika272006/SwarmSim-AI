import json
import math
import struct
from pathlib import Path

vertices = []
indices = []

def box(x,y,z,sx,sy,sz):
    start = len(vertices)
    for a,b,c in [
        (-1,-1,-1),(1,-1,-1),
        (1,1,-1),(-1,1,-1),
        (-1,-1,1),(1,-1,1),
        (1,1,1),(-1,1,1)
    ]:
        vertices.append((
            x+a*sx/2,
            y+b*sy/2,
            z+c*sz/2
        ))
    indices.extend(start+i for i in [
        0,2,1,0,3,2,
        4,5,6,4,6,7,
        0,1,5,0,5,4,
        1,2,6,1,6,5,
        2,3,7,2,7,6,
        3,0,4,3,4,7
    ])

def cylinder(x,y,z,r,h,n=24):
    start=len(vertices)
    for height in (-h/2,h/2):
        for i in range(n):
            a=2*math.pi*i/n
            vertices.append((
                x+r*math.cos(a),
                y+height,
                z+r*math.sin(a)
            ))
    for i in range(n):
        j=(i+1)%n
        indices.extend([
            start+i,start+j,start+n+i,
            start+j,start+n+j,start+n+i
        ])
    for i in range(1,n-1):
        indices.extend([
            start,start+i,start+i+1,
            start+n,start+n+i+1,start+n+i
        ])

# Main body, battery housing and camera
box(0,0,0,.32,.14,.48)
box(0,.09,0,.22,.06,.30)
box(0,-.11,-.17,.13,.10,.12)

# Four motor assemblies and propellers
for x in (-.42,.42):
    for z in (-.42,.42):
        box(x/2,0,z,.48,.045,.065)
        box(0,0,z/2,.065,.045,.48)
        cylinder(x,.055,z,.075,.12)
        cylinder(x,.14,z,.025,.04)
        box(x,.17,z,.36,.012,.045)
        box(x,.17,z,.045,.012,.36)

# Landing gear
for x in (-.14,.14):
    box(x,-.16,0,.035,.16,.035)
    box(x,-.23,0,.04,.025,.38)

vdata=b"".join(struct.pack("<fff",*v) for v in vertices)
idata=b"".join(struct.pack("<H",i) for i in indices)

binary=vdata+idata
binary+=b"\0"*((-len(binary))%4)

gltf={
 "asset":{"version":"2.0","generator":"SwarmSim AI"},
 "scene":0,
 "scenes":[{"nodes":[0]}],
 "nodes":[{"mesh":0}],
 "meshes":[{"primitives":[{
    "attributes":{"POSITION":0},
    "indices":1,
    "material":0
 }]}],
 "materials":[{
    "doubleSided":True,
    "pbrMetallicRoughness":{
      "baseColorFactor":[.24,.28,.32,1],
      "metallicFactor":.65,
      "roughnessFactor":.4
    }
 }],
 "buffers":[{"byteLength":len(binary)}],
 "bufferViews":[
    {"buffer":0,"byteOffset":0,
     "byteLength":len(vdata),"target":34962},
    {"buffer":0,"byteOffset":len(vdata),
     "byteLength":len(idata),"target":34963}
 ],
 "accessors":[
    {"bufferView":0,"componentType":5126,
     "count":len(vertices),"type":"VEC3",
     "min":[min(v[i] for v in vertices) for i in range(3)],
     "max":[max(v[i] for v in vertices) for i in range(3)]},
    {"bufferView":1,"componentType":5123,
     "count":len(indices),"type":"SCALAR"}
 ]
}

j=json.dumps(gltf,separators=(",",":")).encode()
j+=b" "*((-len(j))%4)

length=12+8+len(j)+8+len(binary)

output=(
 struct.pack("<4sII",b"glTF",2,length)
 +struct.pack("<I4s",len(j),b"JSON")+j
 +struct.pack("<I4s",len(binary),b"BIN\0")+binary
)

path=Path(__file__).with_name("quadcopter.glb")
path.write_bytes(output)

print("Generated:",path)
print("Vertices:",len(vertices))
print("Model size:",len(output),"bytes")
