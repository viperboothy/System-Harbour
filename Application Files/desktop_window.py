"""Optional standalone Qt window. All navigation stays on the local controller."""
import sys
import os
import json
from pathlib import Path
from PySide6.QtCore import QUrl, QTimer, QEvent
from PySide6.QtGui import QIcon, QPalette, QColor, QFont
from PySide6.QtWidgets import QApplication, QSystemTrayIcon, QMenu, QInputDialog
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineUrlRequestInterceptor, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView

url=QUrl(sys.argv[1]); app=QApplication([sys.argv[0]]); app.setApplicationName('System Harbour'); app.setDesktopFileName('system-harbour-2-preview' if '--demo' in sys.argv else 'nzxt-rgb-controller')
# Native popup widgets should follow the same dark theme as the HTML.
app.setStyle('Fusion')
palette=QPalette()
for role,color in [('Window','#191b25'),('WindowText','#f3f1fa'),('Base','#242633'),('AlternateBase','#303240'),('Text','#f3f1fa'),('Button','#242633'),('ButtonText','#f3f1fa'),('Highlight','#524469'),('HighlightedText','#ffffff'),('ToolTipBase','#242633'),('ToolTipText','#f3f1fa')]:
    palette.setColor(getattr(QPalette.ColorRole,role),QColor(color))
app.setPalette(palette)
font=app.font(); font.setPointSize(12); app.setFont(font)
def allowed(u): return u.scheme()=='http' and u.host()=='127.0.0.1' and u.port()==url.port()
class LocalOnly(QWebEngineUrlRequestInterceptor):
    def interceptRequest(self,info):
        u=info.requestUrl()
        if not allowed(u) and u.scheme() not in ('data','blob','about'): info.block(True)
class Page(QWebEnginePage):
    def acceptNavigationRequest(self,u,kind,main): return allowed(u) or (not main and u.scheme() in ('data','blob','about'))
from desktop_preferences import load
config=Path(sys.argv[2]); login=len(sys.argv)>3 and sys.argv[3]=='login'
preferences=config/'desktop.json'; activation=config/'desktop-activate'
# Demo runs have no persistent real-hardware preference changes.
if '--demo' in sys.argv: preferences=config/'demo-desktop.json'
parent=os.getppid()
app.setQuitOnLastWindowClosed(False)
icon=QIcon(str(Path(__file__).with_name('icon.svg')))
class Window(QWebEngineView):
    def closeEvent(self,event):
        if tray_enabled() and not quitting and '--demo' not in sys.argv:
            event.ignore(); self.hide()
        else:
            event.accept(); app.quit()
    def changeEvent(self,event):
        super().changeEvent(event)
        if event.type()==QEvent.Type.WindowStateChange and self.isMinimized() and tray_enabled():
            QTimer.singleShot(0,self.hide)
view=Window(); page=Page(view); interceptor=LocalOnly(page); page.profile().setUrlRequestInterceptor(interceptor); view.setPage(page); page.settings().setFontSize(QWebEngineSettings.FontSize.DefaultFontSize,16)
page.settings().setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanAccessClipboard,True)
view.setWindowTitle('System Harbour 2.0 Preview · Simulated devices' if '--demo' in sys.argv else 'System Harbour'); view.setWindowIcon(icon); view.resize(1200,850); view.setUrl(url)
tray=QSystemTrayIcon(icon,app); tray.setToolTip('System Harbour · Demo' if '--demo' in sys.argv else 'System Harbour'); menu=QMenu(); quitting=False

def show_window():
    view.showNormal(); view.raise_(); view.activateWindow()

def quit_app():
    global quitting
    quitting=True; tray.hide(); app.quit()

def tray_enabled():
    return QSystemTrayIcon.isSystemTrayAvailable() and load(preferences)['tray'] and tray.isVisible()

menu.addAction('Open controller',show_window)
menu.addAction('Minimise to tray',lambda: view.hide() if tray_enabled() else view.showMinimized())
menu.addSeparator()
def tray_result(result):
    if isinstance(result,str):
        try: result=json.loads(result)
        except ValueError: result=None
    if not isinstance(result,dict) or not result.get('busy'):
        message=result.get('message','Open the controller for status.') if isinstance(result,dict) else 'Open the controller for status.'
        tray.showMessage('System Harbour',message[:240]); return
    QTimer.singleShot(1500,lambda:page.runJavaScript('JSON.stringify(window.nzxtTrayStatus || null)',tray_result))
def tray_apply(name):
    page.runJavaScript('window.nzxtTrayApply && window.nzxtTrayApply('+json.dumps(name)+'); true',lambda _:QTimer.singleShot(400,lambda:page.runJavaScript('JSON.stringify(window.nzxtTrayStatus || null)',tray_result)))
profile_snapshot=None
profile_request=False
def populate_profiles(result):
    global profile_snapshot,profile_request
    profile_request=False
    if isinstance(result,str):
        try: result=json.loads(result)
        except ValueError: result=None
    profile_snapshot=result if isinstance(result,dict) and isinstance(result.get('names'),list) else None
    if profile_snapshot:
        active=profile_snapshot.get('active')
        screen=profile_snapshot.get('screen')
        hint=' · '.join(str(v)[:70] for v in ('System Harbour',active,screen) if v)
        if tray.toolTip()!=hint: tray.setToolTip(hint)
def refresh_tray_profiles():
    global profile_request
    if profile_request: return
    profile_request=True
    page.runJavaScript('window.nzxtTrayProfiles ? JSON.stringify(window.nzxtTrayProfiles()) : null',populate_profiles)
# Keep a single native chooser; nested tray menus can be empty on some hosts.
page.loadFinished.connect(lambda ok:refresh_tray_profiles() if ok else None)
profile_timer=QTimer(); profile_timer.timeout.connect(refresh_tray_profiles); profile_timer.start(1000)
def choose_profile():
    names=[n for n in (profile_snapshot or {}).get('names',[]) if isinstance(n,str)]
    if not names:
        show_window();refresh_tray_profiles();return
    selected=(profile_snapshot or {}).get('selected')
    name,ok=QInputDialog.getItem(view,'Apply hardware profile','Choose a saved profile:',names,names.index(selected) if selected in names else 0,False)
    if ok: tray_apply(name)
menu.addAction('Apply hardware profile…',choose_profile)
def tray_lights(restore):
    page.runJavaScript('window.nzxtTrayLightingOff && window.nzxtTrayLightingOff('+json.dumps(restore)+'); true',
        lambda _:QTimer.singleShot(400,lambda:page.runJavaScript('JSON.stringify(window.nzxtTrayStatus || null)',tray_result)))
menu.addAction('Lights off temporarily',lambda:tray_lights(False))
menu.addAction('Restore lights',lambda:tray_lights(True))
menu.addSeparator(); menu.addAction('Exit controller',quit_app); tray.setContextMenu(menu)
tray.activated.connect(lambda reason: show_window() if reason in (QSystemTrayIcon.ActivationReason.Trigger,QSystemTrayIcon.ActivationReason.DoubleClick) else None)

def deliver_health_alerts(result):
    if not tray_enabled() or '--demo' in sys.argv: return
    if isinstance(result,list) and result:
        messages=[m[:240] for m in result[:8] if isinstance(m,str)]
        if messages:
            text=messages[0]+(' · '+str(len(messages)-1)+' more; review System Health.' if len(messages)>1 else '')
            tray.showMessage('System Harbour · health warning',text,QSystemTrayIcon.MessageIcon.Warning,10000)

def poll_health_alerts():
    if tray_enabled() and '--demo' not in sys.argv:
        page.runJavaScript('window.nzxtHealthAlerts ? window.nzxtHealthAlerts() : []',deliver_health_alerts)
health_timer=QTimer(); health_timer.timeout.connect(poll_health_alerts); health_timer.start(5000)

def activation_stamp():
    try: return activation.read_text()
    except OSError: return ''
last_activation=activation_stamp()

def tick():
    global last_activation
    if os.getppid()!=parent: quit_app(); return
    want=QSystemTrayIcon.isSystemTrayAvailable() and load(preferences)['tray']
    if want and not tray.isVisible(): tray.show()
    elif not want and tray.isVisible():
        if not view.isVisible(): show_window()
        tray.hide()
    stamp=activation_stamp()
    if stamp!=last_activation: last_activation=stamp; show_window()

tick(); timer=QTimer(); timer.timeout.connect(tick); timer.start(500)
if not (login and load(preferences)['start_hidden'] and tray_enabled()): view.show()
sys.exit(app.exec())
