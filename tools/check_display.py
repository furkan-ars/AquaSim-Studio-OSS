"""Exercise the real Qt/Chromium view with an isolated session on macOS."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
import time
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main
from main import QApplication, Window
from scene_check import MotionCheck, scene_image
from PySide6.QtCore import QTimer, Qt

# Track invalidation across an animation frame, independent of screenshot sampling.
PROBE = """
(() => {
  const canvas = document.querySelector('canvas');
  const gl = canvas.getContext('webgl2') || canvas.getContext('webgl');
  const stats = window.displayCheck = {
    resized:0, exposed:0, sensorOnScreen:0, frames:0, maxGap:0, lost:0
  };
  let cleared=false, last=0;
  canvas.addEventListener('webglcontextlost',()=>stats.lost++);
  for(const prop of ['width','height']){
    const descriptor = Object.getOwnPropertyDescriptor(HTMLCanvasElement.prototype,prop);
    Object.defineProperty(canvas,prop,{
      get(){return descriptor.get.call(this);},
      set(value){descriptor.set.call(this,value);stats.resized++;cleared=true;}
    });
  }
  const clear=gl.clear.bind(gl);
  gl.clear=function(mask){
    if((mask & gl.COLOR_BUFFER_BIT) && !gl.getParameter(gl.FRAMEBUFFER_BINDING)){
      if(gl.isEnabled(gl.SCISSOR_TEST))stats.sensorOnScreen++;
      else {
        cleared=false;
        const now=performance.now();
        if(last)stats.maxGap=Math.max(stats.maxGap,now-last);
        last=now;
        stats.frames++;
      }
    }
    return clear(mask);
  };
  function check(){
    if(cleared)stats.exposed++;
    requestAnimationFrame(check);
  }
  requestAnimationFrame(check);
  // Force scale adaptation only in the test. Keep the observer at display cadence.
  if(window.slowScene){
    const raf=window.requestAnimationFrame.bind(window);
    const end=performance.now()+3200;
    window.requestAnimationFrame=fn=>{
      if(fn.name!=='render'||performance.now()>=end)return raf(fn);
      return setTimeout(()=>raf(fn),40);
    };
  }
  return true;
})()
"""


def exercise(app, folder, slow):
    w = Window(folder)
    w.setWindowTitle("AquaSim Studio · Otomatik görüntü testi")
    w.resize(1280,780)
    w.show()
    samples = []
    motion = MotionCheck()
    unexposed = 0
    def fail(*args):
        traceback.print_exception(*args)
        app.exit(1)
    sys.excepthook = fail

    def begin():
        assert w.webgl
        w.webpage.runJavaScript('window.slowScene='+json.dumps(slow)+';'+PROBE)
        w.start_button.click()
        w.drive(46,67)
        timer.start(100)

    def sample():
        nonlocal unexposed
        if not w.windowHandle().isExposed():
            unexposed += 1
        samples.append(motion.observe(scene_image(w), time.monotonic()))

    def end():
        timer.stop()
        w.webpage.runJavaScript('JSON.stringify(window.displayCheck)', report)

    def report(raw):
        stats = json.loads(raw)
        stats.update(screenshots=len(samples), blank=sum(n<4 for n in samples),
                     repeat_ms=motion.longest_ms, unexposed=unexposed,
                     camera=w.state['sensor']['camera_source'],elapsed=w.state['t'])
        print(json.dumps(stats),flush=True)
        passed = (stats['resized']>0 and stats['frames']>100 and len(samples)>50
                  and not any(stats[k] for k in ('exposed','blank','lost','sensorOnScreen','unexposed'))
                  and stats['camera']=='opencv' and stats['maxGap']<1000
                  and stats['repeat_ms'] < 500)
        w.close()
        app.exit(0 if passed else 1)

    timer = QTimer(w, timerType=Qt.TimerType.PreciseTimer)
    timer.timeout.connect(sample)
    for ms, fn in ((4000,begin),(7500,lambda:w.quality.setCurrentIndex(w.quality.findData('eco'))),
                   (9300,lambda:w.quality.setCurrentIndex(w.quality.findData('balanced'))),
                   (11000,lambda:w.resize(1120,720)),(13000,lambda:w.resize(1280,780)),
                   (14500,lambda:w.draft('astar')),(14600,w.start_mission),
                   (15500,lambda:w.bridge.gesture.emit('orbit',230.,0.)),(17000,w.follow),
                   (22000,end),(29000,lambda:app.exit(2))):
        QTimer.singleShot(ms,fn)
    return app.exec()


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--slow',action='store_true',help='Throttle the first 3.2 seconds to force adaptation')
    parser.add_argument('--resources',type=Path,help='Compare a packaged Resources folder')
    args=parser.parse_args()
    if args.resources:
        main.ROOT=args.resources.resolve(strict=True)
    main.configure_display()
    qt = QApplication([])
    qt.setStyle('Fusion')
    with tempfile.TemporaryDirectory() as data:
        sys.exit(exercise(qt, data, args.slow))
