import QtQuick
import QtQuick3D

Item {
    id: root
    width: 1280
    height: 720
    property var debris: []
    property var obstacles: []
    property bool pool: false
    property bool orbit: false
    property bool capture: false
    property real clockTime: 0
    Behavior on clockTime { NumberAnimation { duration: 50 } }
    readonly property real theta: clockTime / 6
    readonly property real yaw: 57.2957795 * theta
    readonly property real boatX: 600 * Math.sin(theta)
    readonly property real boatZ: 600 * (Math.cos(theta)-1)
    readonly property real angle: theta + (orbit ? clockTime * Math.PI / 4 : 0)

    Node {
        id: world
        DirectionalLight { eulerRotation.x: -46; eulerRotation.y: -45; brightness: 1.35; ambientColor: "#adb4be" }
        Model {
            source: "#Cube"
            y: -5
            scale: Qt.vector3d(60,.1,40)
            materials: PrincipledMaterial { baseColor: root.pool ? "#4db9d3" : "#14778b"; roughness: .32 }
        }
        Repeater3D {
            model: root.obstacles
            delegate: Node {
                required property var modelData
                property bool moving: modelData.vx !== 0 || modelData.vy !== 0
                x: modelData.x*100
                z: -modelData.y*100
                scale: Qt.vector3d(modelData.r,modelData.r,modelData.r)
                Model {
                    source: parent.moving ? "#Cube" : "#Cylinder"
                    y: 26
                    scale: Qt.vector3d(1.8,.55,parent.moving ? .9 : 1.8)
                    materials: PrincipledMaterial { baseColor: parent.parent.moving ? "#09689d" : "#e42b18" }
                }
                Model {
                    source: "#Cylinder"
                    y: 70
                    scale: Qt.vector3d(1,.36,1)
                    materials: PrincipledMaterial { baseColor: "#efefdf" }
                }
            }
        }
        Repeater3D {
            model: root.debris
            delegate: Model {
                required property var modelData
                required property int index
                property bool bottle: modelData.kind === "bottle"
                source: "#Cylinder"
                x: modelData.x*100
                z: -modelData.y*100
                y: 8 + Math.sin(root.clockTime*2 + index)
                scale: Qt.vector3d(.15,bottle ? .34 : .17,.15)
                eulerRotation.z: bottle ? 87 : 8
                eulerRotation.y: index*61
                materials: PrincipledMaterial { baseColor: parent.bottle ? "#ff6200" : "#ff00c0" }
            }
        }
        Node {
            x: root.boatX
            z: root.boatZ
            eulerRotation.y: root.yaw
            Repeater3D {
                model: 2
                delegate: Model {
                    required property int index
                    source: "#Cube"
                    z: index === 0 ? -59 : 59
                    y: 14
                    scale: Qt.vector3d(2,.36,.32)
                    materials: PrincipledMaterial { baseColor: "#ffb833" }
                }
            }
            Model {
                source: "#Cube"
                y: 31
                scale: Qt.vector3d(1.5,.08,1.35)
                materials: PrincipledMaterial { baseColor: "#173149" }
            }
            Model {
                source: "#Cube"
                y: 48
                x: -22
                scale: Qt.vector3d(.8,.32,1.1)
                materials: PrincipledMaterial { baseColor: "#eaf5f6" }
            }
            PerspectiveCamera {
                id: sensorCamera
                x: 12
                y: 84
                eulerRotation: Qt.vector3d(-14,-90,0)
                fieldOfView: 55
                clipNear: 4.5
                clipFar: 32000
            }
        }
        PerspectiveCamera {
            id: operatorCamera
            x: root.boatX - 453.154*Math.cos(root.angle)
            z: root.boatZ + 453.154*Math.sin(root.angle)
            y: 243.31
            eulerRotation: Qt.vector3d(-25,root.angle*57.2957795-90,0)
            fieldOfView: 60
            clipNear: 4.5
            clipFar: 32000
        }
    }
    View3D {
        objectName: "sensor"
        width: 320; height: 180
        visible: root.capture
        importScene: world
        camera: sensorCamera
    }
    View3D {
        anchors.fill: parent
        importScene: world
        camera: operatorCamera
        environment: SceneEnvironment {
            backgroundMode: SceneEnvironment.Color
            clearColor: "#b1ddef"
            antialiasingMode: SceneEnvironment.MSAA
            antialiasingQuality: SceneEnvironment.High
        }
    }
}
