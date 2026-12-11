"""Add a small, reproducible --trace interface to the installed NetAnim source."""
from pathlib import Path
import subprocess

ROOT=Path('/mnt/c/Users/mitra/downloads/NS3/netanim')
def edit(name,transform):
    path=ROOT/'src'/name
    backup=path.with_suffix(path.suffix+'.before-portal')
    if not backup.exists():backup.write_bytes(path.read_bytes())
    updated=transform(backup.read_text())
    if path.read_text()!=updated: path.write_text(updated)

edit('animatormode.h',lambda s:s.replace('  void openPropertyBroswer ();','  void openPropertyBroswer ();\n  bool openTraceFile (QString path, bool autoplay);\n  bool replayFinished (QString path) const;').replace('  bool m_playing;', '  bool m_playing;\n  bool m_portalReplay = false;'))
def animator(s):
    original='''      dispatchEvents ();

      disconnect(m_simulationTimeSlider'''
    replacement='''      // Portal playback: retain every event, render in 20 ms simulation batches.
      const qreal batchEnd = m_currentTime + 0.020;
      do {
        dispatchEvents ();
      } while (m_portalReplay && m_playing && m_state != SIMULATION_COMPLETE && m_currentTime < batchEnd);

      disconnect(m_simulationTimeSlider'''
    if s.count(original) != 1: raise RuntimeError('NetAnim playback source changed; refusing an ambiguous patch')
    return s.replace(original,replacement)+'''
// Portal integration: use the same reset/parser/play path as the file chooser.
bool netanim::AnimatorMode::replayFinished (QString path) const
{
  return m_state == SIMULATION_COMPLETE && m_traceFileName == path;
}

bool
netanim::AnimatorMode::openTraceFile (QString path, bool autoplay)
{
  StatsMode::getInstance ()->systemReset ();
  systemReset ();
  m_traceFileName = path;
  if (!parseXMLTraceFile (path)) return false;
  m_fileOpenButton->setEnabled (true);
  StatsMode::getInstance ()->systemReset ();
  AnimatorScene::getInstance ()->setSceneInfoText ("", false);
  m_showMetaButton->setChecked (false);
  showMetaSlot ();
  m_gridButton->setChecked (false);
  showGridLinesSlot ();
  for (int zoom = 0; zoom < 5; ++zoom) clickZoomInSlot ();
  m_portalReplay = autoplay;
  if (autoplay && !m_playing) clickPlaySlot ();
  if (autoplay) m_updateRateTimer->setInterval (20);
  return true;
}
'''
edit('animatormode.cpp',animator)
def main(s):
    s=s.replace('#include "netanim.h"','''#include "netanim.h"
#include "animatormode.h"
#include <QCommandLineParser>
#include <QFileInfo>
#include <QDir>
#include <QSaveFile>
#include <QJsonDocument>
#include <QJsonObject>
#include <QTimer>
''')
    s=s.replace('  netanim::NetAnim netAnim;', '''  QCommandLineParser options;
  options.addHelpOption ();
  options.addOption (QCommandLineOption ("trace", "Load an ns-3 replay XML", "path"));
  options.addOption (QCommandLineOption ("ready-file", "Write parser acknowledgement JSON", "path"));
  options.addOption (QCommandLineOption ("autoplay", "Start playback after loading"));
  options.process (app);
  const QString trace = options.value ("trace");
  const QString ready = options.value ("ready-file");
  const bool autoplay = options.isSet ("autoplay");
  if (!trace.isEmpty () && !QFileInfo (trace).isFile ()) return 2;
  netanim::NetAnim netAnim;
  if (!trace.isEmpty ()) {
    QTimer::singleShot (0, [&app, &netAnim, trace, ready, autoplay] () {
      bool loaded = netanim::AnimatorMode::getInstance ()->openTraceFile (trace, autoplay);
      QFileInfo info (trace);
      QDir modeDir = info.dir ();
      QString mode = modeDir.dirName ();
      modeDir.cdUp ();
      netAnim.getTabWidget ()->setWindowTitle ("NetAnim - " + modeDir.dirName () + " / " + mode);
      if (!ready.isEmpty ()) {
        QSaveFile file (ready);
        if (!file.open (QIODevice::WriteOnly)) { app.exit (3); return; }
        QJsonObject result;
        result.insert ("loaded", loaded);
        result.insert ("trace", info.canonicalFilePath ());
        result.insert ("pid", static_cast<double> (QCoreApplication::applicationPid ()));
        result.insert ("autoplay", autoplay && loaded);
        file.write (QJsonDocument (result).toJson ());
        if (!file.commit ()) { app.exit (3); return; }
      }
      if (!loaded) { app.exit (2); return; }
      if (!ready.isEmpty ()) {
        QTimer * completion = new QTimer (&app);
        QObject::connect (completion, &QTimer::timeout, &app, [completion, trace, ready] () {
          if (!netanim::AnimatorMode::getInstance ()->replayFinished (trace)) return;
          QSaveFile file (ready + ".finished");
          if (!file.open (QIODevice::WriteOnly)) return;
          QJsonObject result;
          result.insert ("trace", QFileInfo (trace).canonicalFilePath ());
          result.insert ("pid", static_cast<double> (QCoreApplication::applicationPid ()));
          result.insert ("finished", true);
          file.write (QJsonDocument (result).toJson ());
          if (file.commit ()) completion->stop ();
        });
        completion->start (250);
      }
    });
  }''')
    return s
edit('main.cpp',main)
subprocess.run(['cmake','--build',str(ROOT/'build'),'-j2'],check=True)
