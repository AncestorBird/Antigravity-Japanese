"""Exercise the DOM translator in a real browser when Playwright and Chromium are available."""

import json
from pathlib import Path
import shutil
import unittest

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


RUNTIME = Path(__file__).resolve().parents[1] / 'runtime'
CHROMIUM = shutil.which('chromium') or shutil.which('google-chrome')
HUB = 'https://127.0.0.1:58471/'
IDE = 'vscode-file://vscode-app/C:/Program%20Files/Antigravity%20IDE/resources/app/out/vs/code/electron-browser/workbench/'
FIXTURE = '''
<div class="entrance-title">Welcome to Antigravity!</div>
<div class="antigravity-welcome-container">
  <div class="antigravity-welcome-action-button-text">Clone Repository</div>
</div>
<button id="standard">Settings</button>
<section class="antigravity-agent-side-panel">
  <h2 id="heading">General</h2>
  <button><span id="button">  Apply  </span></button>
  <div class="flex flex-col gap-4 w-full max-w-2xl mx-auto">
    <div id="description" class="text-muted-foreground">Configure when follow-up messages are sent.</div>
  </div>
  <input id="input" title="Settings" placeholder="Search" value="Search">
  <textarea id="textarea" placeholder="Search">Settings</textarea>
  <div data-testid="user-message-bubble"><button title="Run">Run</button></div>
  <div data-testid="planner-response-text"><h2>Run</h2></div>
  <button data-project-name="Run">Run</button>
  <div role="treeitem"><span title="Run">Run</span></div>
  <div class="xterm"><button>Run</button></div>
  <div class="monaco-editor"><a role="button">Run</a></div>
  <div class="markdown-body"><h2>Run</h2></div>
  <div contenteditable="plaintext-only"><button>Run</button></div>
  <button><code>Run</code></button>
  <iframe srcdoc="<button>Run</button>"></iframe>
</section>'''


@unittest.skipUnless(sync_playwright and CHROMIUM, 'requires Playwright for Python and Chromium')
class RuntimeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(executable_path=CHROMIUM)
        cls.template = (RUNTIME / 'translate.js').read_text(encoding='utf-8')
        cls.dictionary = (RUNTIME / 'ja.json').read_text(encoding='utf-8')

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()

    def setUp(self):
        self.page = self.browser.new_page()
        self.addCleanup(self.page.close)
        self.page.set_content(FIXTURE)

    def install(self, target, url, child=False):
        script = self.template.replace('/*__TARGET__*/', json.dumps(target)).replace('/*__DICTIONARY__*/', self.dictionary)
        self.page.evaluate('''([runtime, url, child]) => {
          const win = {self: window, top: child ? null : window};
          new Function('location', 'window', runtime)(new URL(url), win);
        }''', [script, url, child])

    def test_desktop_ui_and_user_content(self):
        self.install('desktop', HUB)
        self.assertEqual(self.page.locator('#heading').text_content(), '一般')
        self.assertEqual(self.page.locator('.entrance-title').text_content(), 'Antigravity へようこそ！')
        self.assertEqual(self.page.locator('#button').text_content(), '  適用  ')
        self.assertEqual(self.page.locator('#input').get_attribute('placeholder'), '検索')
        self.assertEqual(self.page.locator('#input').input_value(), 'Search')
        self.assertEqual(self.page.locator('#textarea').input_value(), 'Settings')
        self.assertNotEqual(self.page.locator('#description').text_content(), 'Configure when follow-up messages are sent.')
        for selector in ['[data-testid=user-message-bubble] button', '[data-testid=planner-response-text] h2',
                         '[data-project-name]', '[role=treeitem] span', '.xterm button', '.monaco-editor a',
                         '.markdown-body h2', '[contenteditable] button', 'code']:
            with self.subTest(selector=selector):
                self.assertEqual(self.page.locator(selector).text_content(), 'Run')
        self.assertEqual(self.page.locator('[data-testid=user-message-bubble] button').get_attribute('title'), 'Run')
        self.assertEqual(self.page.frame_locator('iframe').locator('button').text_content(), 'Run')

    def test_dynamic_controls(self):
        self.install('desktop', HUB)
        self.page.evaluate('''() => {
          const late = document.createElement('button');
          late.id = 'late'; late.textContent = 'Apply'; document.body.append(late);
        }''')
        self.page.wait_for_function("document.querySelector('#late').textContent === '適用'")
        self.page.evaluate('''() => {
          document.getElementById('late').firstChild.data = 'Cancel';
          document.getElementById('input').setAttribute('title', 'Search');
        }''')
        self.page.wait_for_function("document.querySelector('#late').textContent === 'キャンセル'")
        self.assertEqual(self.page.locator('#input').get_attribute('title'), '検索')

    def test_ide_workbench_scope(self):
        self.install('ide', IDE + 'workbench.html')
        self.assertEqual(self.page.locator('#standard').text_content(), 'Settings')
        self.assertEqual(self.page.locator('.antigravity-welcome-action-button-text').text_content(), 'リポジトリをクローン')
        self.assertEqual(self.page.locator('#heading').text_content(), '一般')

    def test_agent_manager_window(self):
        self.install('ide', IDE + 'workbench-jetski-agent.html')
        self.assertEqual(self.page.locator('#standard').text_content(), '設定')

    def test_other_documents_are_unchanged(self):
        for target, url, child in [('desktop', HUB, True), ('desktop', 'https://example.org', False),
                                   ('desktop', IDE + 'workbench.html', False), ('ide', HUB, False),
                                   ('ide', IDE + 'index.html', False)]:
            with self.subTest(target=target, url=url, child=child):
                self.install(target, url, child)
                self.assertEqual(self.page.locator('#button').text_content(), '  Apply  ')
