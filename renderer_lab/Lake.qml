import QtQuick
import QtQuick3D
import AquaLab
Item {
    id: root
    property vector3d eyePos: Qt.vector3d(-5,2,2)
    property vector3d ship: Qt.vector3d(0,0,0)
    property real elapsed: 0
    property real thrust: 0
    property int cycle: 0
    property var fleet: []
    FrameAnimation { running: true; onTriggered: root.cycle++ }
    View3D {
        anchors.fill: parent
        environment: SceneEnvironment { antialiasingMode: SceneEnvironment.NoAA; tonemapMode: SceneEnvironment.TonemapModeNone }
        PerspectiveCamera {
            id: viewer
            position: root.eyePos
            clipNear: 0.05; clipFar: 360
            fieldOfView: 55; fieldOfViewOrientation: PerspectiveCamera.Vertical
        }
        CustomMaterial {
            id: lake
            cullMode: Material.NoCulling
            shadingMode: CustomMaterial.Unshaded
            property vector3d eye: root.eyePos
            property vector3d boat: root.ship
            property real clockS: root.elapsed + (root.cycle % 2)*0.000001
            property real power: root.thrust
            property TextureInput noiseMap: TextureInput {
                texture: Texture {
                    source: assetRoot+"noise.png"
                    generateMipmaps: true
                    mipFilter: Texture.Linear
                    tilingModeHorizontal: Texture.Repeat
                    tilingModeVertical: Texture.Repeat
                }
            }
            vertexShader: assetRoot+"water.vert"
            fragmentShader: assetRoot+"water.frag"
        }
        CustomMaterial {
            id: dome
            cullMode: Material.NoCulling
            shadingMode: CustomMaterial.Unshaded
            property vector3d eye: root.eyePos
            vertexShader: assetRoot+"sky.vert"
            fragmentShader: assetRoot+"sky.frag"
        }
        CustomMaterial {
            id: paint
            cullMode: Material.NoCulling
            shadingMode: CustomMaterial.Unshaded
            property vector3d eye: root.eyePos
            vertexShader: assetRoot+"solid.vert"
            fragmentShader: assetRoot+"solid.frag"
        }
        Model { geometry: LakeMesh { key: "sky" }
        materials: [dome] }
        Model { geometry: LakeMesh { key: "water" }
        materials: [lake] }
        Model { geometry: LakeMesh { key: "coast" }
        materials: [paint] }
        Node { id: actors }
        Component {
            id: actor
            Model {
                id: one
                required property string shape
                geometry: LakeMesh { key: one.shape }
                materials: [paint]
            }
        }
    }
    function applyState(raw: string) {
        const f=JSON.parse(raw), c=f[3], v=f[5][0]
        eyePos=Qt.vector3d(c[0],c[1],c[2])
        viewer.lookAt(Qt.vector3d(c[3],c[4],c[5]))
        ship=Qt.vector3d(v[1],v[3],v[4])
        elapsed=f[2];thrust=f[4]
        for(let i=0;i<f[5].length;i++){
            const row=f[5][i]
            if(!fleet[i])fleet.push(actor.createObject(actors,{shape:row[0]}))
            const m=fleet[i]
            m.position=Qt.vector3d(row[1],row[2],row[3])
            m.eulerRotation.y=row[4]*180/Math.PI
            m.scale=Qt.vector3d(row[5],row[5],row[5])
        }
    }
}
