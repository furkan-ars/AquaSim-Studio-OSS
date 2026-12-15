"""Experimental controls. Heavy work runs in one separately cancellable process."""
import json
from pathlib import Path
import sys

from PySide6.QtCore import QProcess
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QFormLayout, QLabel, QMessageBox,
                               QPushButton, QSpinBox, QVBoxLayout, QWidget)

from lab import save_csv, summarize
from simulation import MODES


class Laboratory(QWidget):
    def __init__(self, window):
        super().__init__()
        self.host = window
        self.t = window.t
        self.results = {}
        self.process = QProcess(self)
        self.process.finished.connect(self.finished)
        self.process.readyReadStandardOutput.connect(self.read)
        self.process.errorOccurred.connect(self.error)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        form = QFormLayout()
        layout.addLayout(form)
        self.count = QSpinBox()
        self.count.setRange(1,1000)
        self.count.setValue(10)
        form.addRow('Tohum sayısı', self.count)
        self.seconds = QSpinBox()
        self.seconds.setRange(1,3600)
        self.seconds.setValue(120)
        self.seconds.setSuffix(' s')
        form.addRow('Her koşu', self.seconds)
        self.vary = QCheckBox('Çevre ve sensörleri örnekle')
        self.vary.setChecked(True)
        layout.addWidget(self.vary)

        def action(text, callback):
            button = QPushButton(text)
            button.clicked.connect(callback)
            layout.addWidget(button)
            return button

        self.run = action('Monte Carlo deneyi', self.start)
        self.fit = action('Ölçüm CSV’siyle kalibre et', self.import_data)
        self.stop = action('İptal et', self.cancel)
        self.status = QLabel('Dört görev aynı tohumlarla ve geometrik kamerayla çalışır.')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.export = action('Sonuçları kaydet', self.save)
        self.apply = action('Profili uygula ve sıfırla', self.apply_profile)
        self.apply.hide()
        self.export.setEnabled(False)
        self.stop.hide()

    def import_data(self):
        path, _ = QFileDialog.getOpenFileName(self,self.t('Durgun su ölçümleri'),'','CSV (*.csv)')
        if path:
            self.launch(['--calibrate',path], 'fit')

    def start(self, checked=False, *, quick=False):
        count, seconds = (1,120) if quick else (self.count.value(),self.seconds.value())
        self.total = 4*count
        args = ['--count',str(count),'--seconds',str(seconds)]
        if quick or not self.vary.isChecked():
            args.append('--fixed')
        self.launch(args, 'quick' if quick else 'experiment')

    def busy(self, value):
        for widget in (self.host.compare_button,self.run,self.fit,self.count,self.seconds,self.vary):
            widget.setEnabled(not value)
        self.stop.setVisible(value)

    def launch(self, args, kind):
        self.kind, self.cancelled = kind, False
        self.rows, self.buffer = [], b''
        self.cfg = self.host.state['cfg'].copy()
        self.args = args
        self.label = self.host.comparison if kind=='quick' else self.status
        self.results.pop(self.label, None)
        self.t.caption(self.label,'Hesaplanıyor…')
        self.busy(True)
        self.apply.hide()
        self.export.setEnabled(False)
        script = [] if getattr(sys,'frozen',False) else [str(Path(__file__).with_name('main.py'))]
        self.process.start(sys.executable, script+['--lab','--config',json.dumps(self.cfg),*args])

    def read(self):
        self.buffer += bytes(self.process.readAllStandardOutput())
        while b'\n' in self.buffer:
            line, self.buffer = self.buffer.split(b'\n',1)
            if line.strip():
                self.rows.append(json.loads(line))
        if self.kind != 'fit':
            self.t.caption(self.label,'{n} / {total} koşu tamamlandı', n=len(self.rows), total=self.total)

    def error(self, code):
        if code == QProcess.ProcessError.FailedToStart:
            self.busy(False)
            self.t.caption(self.label,self.process.errorString())

    def finished(self, code, status):
        self.read()
        self.busy(False)
        error = bytes(self.process.readAllStandardError()).decode(errors='replace').strip()
        if self.cancelled:
            self.t.caption(self.label,'İptal edildi.')
            return
        if code or not self.rows:
            message = error.splitlines()[-1].removeprefix('ValueError: ') if error else 'Deney tamamlanamadı.'
            self.t.caption(self.label, message)
            return
        if self.kind=='fit':
            self.apply.show()
        self.results[self.label] = (self.kind, self.rows)
        self.refresh_language()
        self.export.setEnabled(True)

    def refresh_language(self):
        t = self.t
        for label, (kind, rows) in self.results.items():
            if kind=='fit':
                profile = rows[0]
                lines = [t('Doğrulama · {n} örnek').format(n=profile['validation']),
                         t('İvme RMSE · önce → sonra')]
                for axis, e in profile['errors'].items():
                    lines.append(f"{axis}   {e['before']:.3g} → {e['after']:.3g}")
            else:
                lines = [t('Koşu ortalamaları')]
                for mode, result in summarize(rows).items():
                    area = t.percent(f"{result['Alan tarama']['mean']:.1f}")
                    lines.append(f"{t(MODES[mode])} · {result['count']['mean']:.1f} {t('nesne')}\n"
                        f"{result['distance']['mean']:.1f} m  ·  {result['wh']['mean']:.2f} Wh\n"
                        f"{area} {t('alan')}  ·  {result['contacts']}/{result['n']} {t('temaslı koşu')}")
            label.setText('\n\n'.join(lines))

    def apply_profile(self):
        profile = self.rows[0]
        if any(self.host.cfg[k] != profile[k] for k in ('mass','track')):
            QMessageBox.warning(self,self.t('Kalibrasyon'),self.t('Kütle veya motor aralığı değişti. Tekrar kalibre edin.'))
            return
        self.host.cfg.update(hydro=profile['hydro'])
        self.host.reset()
        self.results.pop(self.status, None)
        self.t.caption(self.status,'Profil bu oturumun dinamik modeline uygulandı.')
        self.apply.hide()

    def save(self):
        try:
            if self.kind == 'fit':
                self.host.save('json',lambda path: self.write(path,self.rows[0]))
            else:
                self.host.save('csv',lambda path: save_csv(path,self.rows))
                self.host.save('json',lambda path: self.write(path,dict(config=self.cfg,
                               args=self.args,summary=summarize(self.rows))))
        except OSError as exc:
            QMessageBox.warning(self,self.t('Dışa aktarım'),self.t(str(exc)))

    @staticmethod
    def write(path, data):
        Path(path).write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding='utf-8')

    def cancel(self):
        if self.process.state() != QProcess.ProcessState.NotRunning:
            self.cancelled = True
            self.process.kill()
