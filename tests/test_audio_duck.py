import unittest
from contextlib import ExitStack
from queue import Queue
from threading import Event, Thread
from unittest.mock import Mock

from jarvis.audio_duck import PlaybackLevels, serve


class Channels:
    def __init__(self, *levels):
        self.levels = levels

    def read(self):
        return self.levels

    def write(self, levels):
        self.levels = tuple(levels)


class PlaybackTests(unittest.TestCase):
    def test_stereo_balance_new_sessions_and_manual_edits(self):
        levels = PlaybackLevels()
        music, video, silent = Channels(.8, .4), Channels(.6), Channels(0)
        released = Mock()
        for name, output in (("music", music), ("music", music), ("video", video), ("silent", silent)):
            with ExitStack() as owner:
                owner.callback(released, name)
                levels.lower(name, output, owner)
        self.assertEqual((music.levels, video.levels, silent.levels), ((.2, .1), (.15,), (0,)))
        music.write((.35, .1))
        levels.restore()
        levels.restore()
        self.assertEqual((music.levels, video.levels), ((.35, .4), (.6,)))
        self.assertEqual(released.call_count, 4)

    def test_disconnected_session_does_not_prevent_other_restores(self):
        levels = PlaybackLevels()
        disconnected, music = Channels(.8), Channels(.4)
        for name, output in (("headphones", disconnected), ("music", music)):
            with ExitStack() as owner:
                levels.lower(name, output, owner)
        disconnected.read = Mock(side_effect=OSError("disconnected"))
        levels.restore()
        self.assertEqual(music.levels, (.4,))

    def test_owner_pipe_closing_restores_without_an_end_message(self):
        pipe = Queue()
        lowered = Event()
        levels = Mock()
        levels.scan.side_effect = lambda devices: lowered.set()
        thread = Thread(target=serve, args=(iter(pipe.get, None), levels, None), daemon=True)
        thread.start()
        try:
            pipe.put(b"on\n")
            self.assertTrue(lowered.wait(2))
        finally:
            pipe.put(None)
            thread.join(2)
        self.assertFalse(thread.is_alive())
        levels.restore.assert_called_once()
