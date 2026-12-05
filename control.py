"""You stay in control of what the app remembers.

Edit or delete a person, close/reopen or delete a situation, delete a task, and
forget a whole recording together with everything that was learned from it.
"""
import json
import shutil

import brain
import learning
import homework


def _save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


# --- people ----------------------------------------------------------------------

def edit_person(person_id, name=None, about=None, role=None):
    db = brain.load_people()
    for person in db["people"]:
        if person["id"] == person_id:
            if name is not None and name.strip():
                person["name"] = " ".join(name.split())[:60]
                person["name_known"] = True
            if about is not None:
                person["about"] = " ".join(about.split())[:300]
            if role in brain.ROLES:
                person["role"] = role
                person["role_by_you"] = True   # later summaries keep your choice
            person["edited_by_you"] = True
            _save(brain.PEOPLE, db)
            return True
    return False


def delete_person(person_id):
    if person_id == "you":
        return False
    db = brain.load_people()
    before = len(db["people"])
    db["people"] = [p for p in db["people"] if p["id"] != person_id]
    db["links"] = [l for l in db["links"] if person_id not in (l["a"], l["b"])]
    _save(brain.PEOPLE, db)
    threads = brain.load_threads()
    for thread in threads["threads"]:
        thread["people"] = [p for p in thread.get("people", []) if p != person_id]
    _save(brain.THREADS, threads)
    return len(db["people"]) < before


def delete_fact(person_id, index):
    db = brain.load_people()
    for person in db["people"]:
        if person["id"] == person_id and 0 <= index < len(person.get("facts", [])):
            person["facts"].pop(index)
            _save(brain.PEOPLE, db)
            return True
    return False


# --- situations --------------------------------------------------------------------

def set_thread_status(thread_id, status):
    """Close or reopen a situation yourself. A newer recording can still change it."""
    db = brain.load_threads()
    for thread in db["threads"]:
        if thread["id"] == thread_id and status in ("open", "done"):
            newest = max((e["source"] for e in thread.get("events", [])), default="")
            thread["status_by_you"] = {"status": status, "after": newest}
            thread["status"] = status
            _save(brain.THREADS, db)
            return True
    return False


def delete_thread(thread_id):
    db = brain.load_threads()
    before = len(db["threads"])
    db["threads"] = [t for t in db["threads"] if t["id"] != thread_id]
    _save(brain.THREADS, db)
    return len(db["threads"]) < before


# --- tasks ---------------------------------------------------------------------------

def tasks():
    """Tasks with a stable key, newest first, for the app's To do list."""
    out = []
    for task in homework.load_tasks():
        out.append({**task, "key": f"{task['source']}|{task['title']}"})
    return sorted(out, key=lambda t: (t.get("due") or "9999", t["source"]))


def delete_task(key):
    """Remove a task from the app."""
    source, _, title = key.partition("|")
    items = homework.load_tasks()
    keep = [t for t in items if not (t["source"] == source and t["title"] == title)]
    homework.save_tasks(keep)
    return len(keep) < len(items)


# --- sorting and merging ------------------------------------------------------------

def set_subject(class_id, subject):
    """Put a recording in another class. Kept even when it is summarized again."""
    folder = brain.recording_folder(class_id)
    subject = " ".join(str(subject).split())[:40]
    if folder is None or not subject:
        return False
    meta = brain.read_meta(folder)
    meta.update({"subject": subject, "subject_by_you": True})
    _save(folder / "meta.json", meta)
    brain.rebuild_subject_folders()
    return True


def merge_people(keep_id, other_id):
    """Two cards that are one person ("Business teacher" and "Mr. Novak"): move everything
    from other into keep, remember the other name as an alias, then remove the other card."""
    if keep_id == other_id or "you" in (keep_id, other_id):
        return False
    db = brain.load_people()
    by_id = {p["id"]: p for p in db["people"]}
    keep, other = by_id.get(keep_id), by_id.get(other_id)
    if not keep or not other:
        return False
    texts = {f["text"] for f in keep.get("facts", [])}
    keep["facts"] = keep.get("facts", []) + [f for f in other.get("facts", [])
                                              if f["text"] not in texts]
    aliases = set(keep.get("aliases", [])) | set(other.get("aliases", [])) | {other["name"]}
    keep["aliases"] = sorted(a for a in aliases if a.lower() != keep["name"].lower())[:12]
    if not keep.get("about") and other.get("about"):
        keep["about"] = other["about"]
    if keep.get("role", "other") == "other" and other.get("role"):
        keep["role"] = other["role"]
    keep["edited_by_you"] = True
    links, seen = [], set()
    for link in db.get("links", []):
        a = keep_id if link["a"] == other_id else link["a"]
        b = keep_id if link["b"] == other_id else link["b"]
        if a != b and (a, b, link["how"]) not in seen:
            seen.add((a, b, link["how"]))
            links.append({**link, "a": a, "b": b})
    db["links"] = links
    db["people"] = [p for p in db["people"] if p["id"] != other_id]
    _save(brain.PEOPLE, db)
    threads = brain.load_threads()
    for thread in threads.get("threads", []):
        thread["people"] = sorted({keep_id if p == other_id else p
                                   for p in thread.get("people", [])})
    _save(brain.THREADS, threads)
    promises = brain.load_promises()
    for promise in promises:
        if promise.get("person") == other_id:
            promise["person"] = keep_id
    brain.save_promises(promises)
    return True


# --- promises and favours -------------------------------------------------------------

def promises():
    out = [{**p, "key": brain.promise_key(p)} for p in brain.load_promises()]
    return sorted(out, key=lambda p: (p.get("done", False), p.get("due") or "9999", p["source"]))


def promise_done(key, done=True):
    items = brain.load_promises()
    for item in items:
        if brain.promise_key(item) == key:
            item["done"] = bool(done)
            brain.save_promises(items)
            return True
    return False


def delete_promise(key):
    items = brain.load_promises()
    keep = [p for p in items if brain.promise_key(p) != key]
    brain.save_promises(keep)
    return len(keep) < len(items)


# --- whole recordings ----------------------------------------------------------------

def forget_recording(class_id):
    """Delete a recording and everything the app learned from it: its notes about
    people and situations, its tasks, its learned words and lessons."""
    folder = brain.recording_folder(class_id)
    if folder is None:
        return False
    names = [class_id] + [n for n in brain.read_meta(folder).get("split_into", [])
                          if brain.RECORDING_ID.fullmatch(str(n))]
    people, threads = brain.load_people(), brain.load_threads()
    for name in names:
        people = brain.forget(people, name)
        threads = brain.forget_threads(threads, name)
    _save(brain.PEOPLE, people)
    _save(brain.THREADS, threads)

    homework.save_tasks([t for t in homework.load_tasks() if t["source"] not in names])
    brain.save_promises([p for p in brain.load_promises() if p["source"] not in names])
    import study
    study.save_cards([c for c in study.load_cards() if c.get("source") not in names])

    db = learning.load()
    for key, word in list(db["words"].items()):
        word["sources"] = [s for s in word["sources"] if s not in names]
        if not word["sources"]:
            del db["words"][key]
    db["lessons"] = [l for l in db["lessons"] if l.get("source") not in names]
    learning.save(db)

    parent_name = brain.read_meta(folder).get("from")
    if parent_name and not brain.RECORDING_ID.fullmatch(str(parent_name)):
        parent_name = None
    for name in names:
        target = brain.CLASSES / name
        if target.is_dir():
            shutil.rmtree(target)
    if parent_name:   # a part of a split day: the day no longer lists it
        parent = brain.CLASSES / parent_name
        meta = brain.read_meta(parent)
        if meta.get("split_into"):
            meta["split_into"] = [n for n in meta["split_into"] if n != class_id]
            _save(parent / "meta.json", meta)
    brain.rebuild_subject_folders()
    return True
