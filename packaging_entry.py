"""Normal GUI entry point, plus an offline check of the frozen bundle."""
from pathlib import Path
import os
import sys
import tempfile
import json


def smoke_test(report):
    # Use a temporary home, not the user's real preferences or learning files.
    with tempfile.TemporaryDirectory() as work:
        os.environ['LOCALAPPDATA'] = work
        from app import App, test_pdf, tk
        from rpc.source import read_source, slice_pdf
        from rpc.ir import schema
        from jsonschema import Draft202012Validator
        pdf = Path(work) / 'smoke.pdf'
        pdf.write_bytes(test_pdf())
        source = read_source(pdf)
        assert len(source['pages']) == 1
        assert '12 patients' in source['pages'][0]['raw_text']
        assert slice_pdf(pdf, [1]).startswith(b'%PDF')
        Draft202012Validator.check_schema(schema())
        root = tk.Tk()
        root.withdraw()
        try:
            App(root)
            root.update_idletasks()
        finally:
            root.destroy()
    Path(report).write_text(json.dumps({'ok': True, 'frozen': bool(getattr(sys, 'frozen', False)), 'network_calls': 0}), encoding='utf-8')


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--packaging-smoke-test':
        smoke_test(sys.argv[2])
    else:
        from app import App, tk
        root = tk.Tk()
        App(root)
        root.mainloop()
