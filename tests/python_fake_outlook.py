"""Minimale Nachbildung des Outlook-Objektmodells für Tests ohne Windows."""
from __future__ import annotations

import itertools
import re
from datetime import datetime

_ids = itertools.count(1)


class FakeComError(Exception):
    """Wie pywintypes.com_error: (hresult, Text, excepinfo, argerror).
    excepinfo = (wcode, Quelle, Beschreibung, Hilfedatei, Hilfekontext, scode)"""
    def __init__(self, hresult, message="COM-Fehler", excepinfo=None):
        super().__init__(hresult, message, excepinfo, None)


class FakeMail:
    Class = 43
    MessageClass = "IPM.Note"

    def __init__(self, entry_id, subject, received: datetime, categories="", body="Text", sender="Absender"):
        self.EntryID = entry_id
        self.Subject = subject
        self.ReceivedTime = received
        self.LastModificationTime = received
        self.Categories = categories
        self.Body = body
        self.SenderName = sender
        self.SenderEmailAddress = f"{sender.lower().replace(' ', '.')}@example.com"
        self.To = "Empfänger"
        self.SentOn = received
        self.ConversationID = f"CONV-{entry_id}"
        self.Attachments = FakeAttachments([])
        self.UserProperties = FakeUserProperties()
        self.Parent = None
        self.saved = 0
        self.displayed = 0
        self.activated = 0

    @property
    def GetInspector(self):
        mail = self

        class _Inspector:
            def Activate(self_inner):
                mail.activated += 1
        return _Inspector()

    def Save(self):
        self.saved += 1

    def Display(self, modal=False):
        self.displayed += 1

    def Reply(self):
        self.last_draft = FakeDraft("AW: " + self.Subject, getattr(self, "draft_format", 2))
        self.last_draft.reply_all = False
        return self.last_draft

    def ReplyAll(self):
        self.last_draft = FakeDraft("AW: " + self.Subject, getattr(self, "draft_format", 2))
        return self.last_draft

    def Move(self, target):
        """Wie bei Exchange: Das verschobene Element bekommt eine neue EntryID."""
        self.Parent._items.remove(self)
        self.EntryID = f"MOVED{next(_ids)}"
        target.add(self)
        return self


class FakeAttachment:
    def __init__(self, name):
        self.FileName = name


class FakeAttachments:
    def __init__(self, names):
        self._items = [FakeAttachment(n) for n in names]

    @property
    def Count(self):
        return len(self._items)

    def Item(self, i):          # 1-basiert wie in Outlook
        return self._items[i - 1]


class FakeUserProperty:
    def __init__(self, name, value=None, owner=None):
        self.Name = name
        self.Value = value
        self._owner = owner

    def Delete(self):
        if self._owner is not None:
            self._owner._props.pop(self.Name, None)


class FakeUserProperties:
    def __init__(self):
        self._props = {}

    def Find(self, name):
        return self._props.get(name)

    def Add(self, name, kind, add_to_folder=True):
        prop = self._props[name] = FakeUserProperty(name, owner=self)
        return prop


class FakeDraft:
    """Antwortentwurf aus ReplyAll(): HTML wie in Outlook, wird nur angezeigt."""
    def __init__(self, subject, body_format=2):
        self.Subject = subject
        self.BodyFormat = body_format
        self.HTMLBody = "<html><head></head><body lang=DE><p>Zitat</p></body></html>"
        self.Body = "Zitat"
        self.displayed = 0

    def Display(self, modal=False):
        self.displayed += 1


class FakeItems:
    # Wird von Tests gesetzt, um einen von Outlook abgelehnten Filter zu simulieren
    restrict_fails = False

    def __init__(self, items):
        self._items = list(items)
        self._pos = 0
        self.restrict_calls = []

    @property
    def Count(self):
        return len(self._items)

    def Restrict(self, flt):
        """Unterstützt nur das, was die App nutzt: [Categories] = 'X' OR …"""
        if FakeItems.restrict_fails:
            raise FakeComError(-2147352567)
        names = {n.replace("''", "'").casefold() for n in re.findall(r"'((?:[^']|'')*)'", flt)}
        hits = [i for i in self._items
                if {c.strip().casefold() for c in (i.Categories or "").split(";")} & names]
        return FakeItems(hits)

    def Sort(self, prop, descending):
        field = prop.strip("[]")
        self._items.sort(key=lambda i: getattr(i, field), reverse=descending)

    def GetFirst(self):
        self._pos = 0
        return self.GetNext()

    def GetNext(self):
        if self._pos >= len(self._items):
            return None
        item = self._items[self._pos]
        self._pos += 1
        return item


class FakeFolders(list):
    """Outlook-Folders: iterierbar und ``Add(name)``."""

    def __init__(self, parent=None, items=()):
        super().__init__()
        self._parent = parent
        for item in items:
            self.append(item)
            item.Parent = parent

    def Add(self, name):
        folder = FakeFolder(name)
        folder.Parent = self._parent
        self.append(folder)
        return folder


class FakeFolder:
    DefaultItemType = 0   # Mail-Ordner

    def __init__(self, name, items=(), subfolders=()):
        self.Name = name
        self.Parent = None
        self.EntryID = f"FOLDER-{name}-{next(_ids)}"
        self.StoreID = "STORE"
        self._items = []
        self.Folders = FakeFolders(self, subfolders)
        for item in items:
            self.add(item)

    def add(self, item):
        item.Parent = self
        self._items.append(item)

    def MoveTo(self, new_parent):
        """Wie Folder.MoveTo: Ordner unter einen anderen Elternordner hängen."""
        if self.Parent is not None and self in self.Parent.Folders:
            self.Parent.Folders.remove(self)
        self.Parent = new_parent
        if self not in new_parent.Folders:
            new_parent.Folders.append(self)

    @property
    def Items(self):
        return FakeItems(self._items)

    def all_items(self):
        yield from self._items
        for sub in self.Folders:
            yield from sub.all_items()


class FakeCategory:
    def __init__(self, name, color):
        self.Name = name
        self.Color = color


class FakeCategories(list):
    def Add(self, name, color):
        self.append(FakeCategory(name, color))


class FakeNamespace:
    def __init__(self, inbox_items, subfolders=(), root_folders=(), sent_items=()):
        self.inbox = FakeFolder("Posteingang", inbox_items, subfolders)
        self.sent = FakeFolder("Gesendete Elemente", sent_items)
        calendar = FakeFolder("Kalender")
        calendar.DefaultItemType = 1
        self.root = FakeFolder("Postfach", (), [self.inbox, self.sent, calendar, *root_folders])
        self.Categories = FakeCategories([FakeCategory("Status: Offen", 8), FakeCategory("Wichtig", 1)])

        class _Entry:
            Address = "ich@example.com"

        class _User:
            AddressEntry = _Entry()
            Name = "Ich"
        self.CurrentUser = _User()

    def GetDefaultFolder(self, n):
        assert n in (5, 6)
        return self.inbox if n == 6 else self.sent

    def GetItemFromID(self, entry_id, store_id):
        for item in self.root.all_items():
            if item.EntryID == entry_id:
                return item
        raise FakeComError(-2147221233)
