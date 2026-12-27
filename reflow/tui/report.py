"""The TUI's "Report a Bug" form (task Z-05). What it sends and how: reflow/publik_report.py."""
from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Static, TextArea

from reflow import publik_report as report
from reflow.tui.project import dropped_paths

EMPTY = {"text": "", "shots": "", "email": ""}


class ReportScreen(ModalScreen):
    """The draft lives in `draft` (the app's), so closing the form keeps the text until it's sent."""
    BINDINGS = [("escape", "close", "Close")]
    CSS = """
    ReportScreen { align: center middle; }
    #report { width: 76; max-width: 100%; height: auto; max-height: 100%; background: $surface; border: round $primary; padding: 0 1; }
    #report-head { height: auto; }
    #report-head Label { width: 1fr; text-style: bold; }
    #report-text { height: 6; }
    #report Input { margin: 0; background: $boost; }
    #report-also { color: $text-muted; }
    #report-status { color: $warning; }
    #report Button { margin: 0; }
    """

    def __init__(self, draft: dict, also: str) -> None:
        super().__init__()
        self.draft, self.also, self.sending, self.sent = draft, also, False, False

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="report"):
            with Horizontal(id="report-head"):
                yield Label(report.TITLE)
                yield Button("Close", id="report-close", compact=True)
            yield Label("What went wrong?")
            yield TextArea(self.draft["text"], id="report-text", tab_behavior="focus",
                           placeholder="What did you do? What happened? What did you expect?")
            yield Label("Screenshots (optional)")
            yield Input(self.draft["shots"], id="report-shots", compact=True,
                        placeholder=f"Drag up to {report.SHOTS} pictures here, or type their paths")
            yield Label("Email (optional)")
            yield Input(self.draft["email"], id="report-email", compact=True, placeholder="We write to you when it is fixed")
            note = f"\n{report.KEY_NOTE}" if report._key() else ""
            yield Static(f"Also sent:\n{self.also}{note}", id="report-also", markup=False)
            yield Static("", id="report-status", markup=False)
            yield Button("Send Report", id="report-send", variant="primary", compact=True)

    def on_mount(self) -> None:
        self.query_one("#report-text").focus()
        self._refresh()

    def _refresh(self, status: str | None = None) -> None:
        button = self.query_one("#report-send", Button)
        button.label = "Sending..." if self.sending else "Done" if self.sent else "Send Report"
        button.disabled = self.sending or not (self.sent or len(self.draft["text"].strip()) >= report.LEAST)
        if status is not None:
            self.query_one("#report-status", Static).update(status)

    def on_text_area_changed(self, event: TextArea.Changed) -> None:
        event.stop()
        if not self.sent:
            self.draft["text"] = event.text_area.text
            self._refresh()

    def on_input_changed(self, event: Input.Changed) -> None:
        event.stop()                                # the app uploads PDFs dropped into its own boxes
        if not self.sent:
            self.draft[event.input.id.removeprefix("report-")] = event.value

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()

    def on_paste(self, event) -> None:
        event.stop()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        if event.button.id == "report-close" or self.sent:
            self.action_close()
            return
        shots = dropped_paths(self.draft["shots"])
        if self.draft["shots"].strip() and not shots:
            self._refresh("Can't open that screenshot. Check the path, or clear the box.")
            return
        self.sending = True
        self._refresh("")
        self._send(self.draft["text"], self.draft["email"], shots)

    @work(thread=True)
    def _send(self, text: str, email: str, shots: list) -> None:
        ok, why = report.send(text, email=email, screenshots=shots, also=self.also)
        self.app.call_from_thread(self._answered, ok, why)

    def _answered(self, ok: bool, why: str) -> None:
        self.sending, self.sent = False, ok
        if ok:
            self.draft.update(EMPTY)                # also when the form was closed while it sent
        if self.is_mounted:
            self._refresh(report.THANKS if ok else f"{why} Your text stays here.")

    def action_close(self) -> None:
        self.dismiss()
