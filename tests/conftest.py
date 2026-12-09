import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["OWNER_PASSWORD"] = "secret"
os.environ["BOT_TOKEN"] = ""
os.environ["BOT_USERNAME"] = "test_bot"
