"""Saved profiles need the cooling progress window even when the Cooling tab is hidden."""
from html.parser import HTMLParser
from pathlib import Path
import unittest


class DialogTree(HTMLParser):
    VOID = set('area base br col embed hr img input link meta param source track wbr'.split())

    def __init__(self):
        super().__init__()
        self.parents = []
        self.controls = {}

    def handle_starttag(self, tag, attrs):
        identifier = dict(attrs).get('id')
        if identifier in ('masterCoolingProgress', 'masterCoolingCancel', 'masterCoolingClose'):
            self.controls.setdefault(identifier, []).append(tuple(self.parents))
        if tag not in self.VOID:
            self.parents.append((tag, identifier))

    def handle_endtag(self, tag):
        for i in range(len(self.parents) - 1, -1, -1):
            if self.parents[i][0] == tag:
                del self.parents[i:]
                return


class SavedProfileProgress(unittest.TestCase):
    def test_modal_is_independent_of_the_active_page(self):
        tree = DialogTree()
        tree.feed(Path(__file__).with_name('interface.html').read_text(encoding='utf8'))
        tree.close()
        # showModal() blocks input outside the dialog even when a hidden
        # ancestor makes the entire dialog, including Close, invisible.
        modal, = tree.controls['masterCoolingProgress']
        self.assertEqual(modal[-1][0], 'body', modal)
        for button in ('masterCoolingCancel', 'masterCoolingClose'):
            with self.subTest(button=button):
                parents, = tree.controls[button]
                self.assertIn(('dialog', 'masterCoolingProgress'), parents)


if __name__ == '__main__':
    unittest.main()
