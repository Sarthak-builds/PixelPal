"""Everything the wizard needs, in one object (spec 12). Pages get it from `request.app.state`.

External parts sit behind Protocols, so tests pass fakes. `settings()` reads the environment and
`config.toml` each time, because the wizard changes the file while it runs.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from pixelpal.api.guard import LaunchSessions
from pixelpal.config import Settings
from pixelpal.security.keys import KeyStore
from pixelpal.setup.folder_picker import FolderPicker
from pixelpal.setup.location import DiskProbe
from pixelpal.setup.models import FileProbe
from pixelpal.setup.progress import Estimator
from pixelpal.setup.recovery import Challenge
from pixelpal.setup.state import Situation, Step, detect, is_complete
from pixelpal.setup.store import SetupStore
from pixelpal.setup.suggestions import Suggestion, default_suggestions
from pixelpal.setup.worker import WorkerController


@dataclass
class SetupContext:
    config_path: Path
    key_store: KeyStore
    hmac_store: KeyStore
    picker: FolderPicker
    disk: DiskProbe
    files: FileProbe
    worker: WorkerController
    clock: Callable[[], datetime]
    settings_factory: Callable[[], Settings] = Settings
    suggest: Callable[[], Sequence[Suggestion]] = default_suggestions
    registry: LaunchSessions = field(default_factory=LaunchSessions)
    challenges: dict[str, Challenge] = field(default_factory=dict)  # session id -> challenge
    # Set by the welcome page when the person confirms 'start fresh' over an old key (grill Q12).
    replace_old_key: bool = False
    estimator: Estimator = field(default_factory=Estimator)
    store: SetupStore = field(init=False)

    def __post_init__(self) -> None:
        self.store = SetupStore(self.config_path)

    def settings(self) -> Settings:
        return self.settings_factory()

    def situation(self) -> Situation:
        return detect(self.settings(), self.key_store)

    def current_step(self) -> Step:
        return self.store.step() or Step.WELCOME

    def complete(self) -> bool:
        return is_complete(self.situation(), self.store.step())
