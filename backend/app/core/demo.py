"""Single-process disposable test store. Never syncs to Firestore."""

from copy import deepcopy
from types import SimpleNamespace
from uuid import uuid4


class Collection:
    def __init__(self, docs=None, filters=()):
        self.docs = {} if docs is None else docs
        self.filters = filters

    def document(self, key=None):
        key = key or uuid4().hex

        def snapshot():
            data = deepcopy(self.docs.get(key))
            return SimpleNamespace(
                id=key, exists=data is not None, to_dict=lambda: deepcopy(data)
            )

        return SimpleNamespace(
            id=key,
            get=snapshot,
            delete=lambda: self.docs.pop(key, None),
            set=lambda d: self.docs.update({key: deepcopy(d)}),
            update=lambda d: self.docs[key].update(deepcopy(d)),
        )

    def where(self, field, op, value):
        assert op == "=="
        return Collection(self.docs, self.filters + ((field, value),))

    def stream(self):
        return [
            self.document(k).get()
            for k, d in list(self.docs.items())
            if all(d.get(f) == v for f, v in self.filters)
        ]


class Store:
    def __init__(self):
        self.tables = {}

    def collection(self, name):
        return self.tables.setdefault(name, Collection())
