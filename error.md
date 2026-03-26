# Bug Bounty Workshop — Found Bugs

10 bugs found across the app.

---

## Bug 1 — `accounts/signals.py:10`

`UserProfile.objects.create()` runs on every `User` save, not just on new accounts. Password changes, admin edits — any update triggers it, which hits the `OneToOneField` unique constraint and throws an `IntegrityError`.

`post_save` fires for both inserts and updates. Without `if created:`, there's no way to tell them apart. Add the guard before the create call and the problem goes away.

---

## Bug 2 — `halftone_project/middleware.py:49`

The rate limit filter is backwards. `timestamp__lte=window` selects logs *older* than the cutoff — all the past activity — not the recent window. Since `window` is `now - 5min`, `__lte` picks up everything before that point. The limiter never fires.

Change `timestamp__lte=window` to `timestamp__gte=window`.

---

## Bug 3 — `processor/halftone.py:34–35`

Classic halftone renders inverted: bright areas get big dots, dark areas get small ones. That's the opposite of how halftone is supposed to work.

The formula is `intensity = avg / 255`, so high brightness maps to large radius. The diamond and line styles both get this right by using `darkness = 1 - (avg / 255)` instead. One-character fix: change `intensity = avg / 255` to `intensity = 1 - (avg / 255)`.

---

## Bug 4 — `processor/models.py:26–27`

The share token is generated before the object is saved, so `self.pk` and `self.uploaded_at` are both `None` at that point. Every new public image from the same user ends up with the same token (`md5("user_id-None-None")[:12]`). The second upload hits a unique constraint violation.

Both values are only assigned during the DB insert inside `super().save()`. Call `super().save()` first, then generate and persist the token in a second save.

---

## Bug 5 — `processor/batch.py:28`

`processed_count` tracks the loop index, not actual successes. `batch.processed_count = i + 1` keeps incrementing even when an image fails — `i` is the position across all iterations, not a count of the ones that worked. The `continue` on failure skips that image, but the next successful `i` is already one higher.

Use a separate `success_count` variable that only increments when processing actually succeeds.

---

## Bug 6 — `processor/views.py:67`

Infinite scroll shows duplicate items at page boundaries. `pk__lte=int(after_id)` is inclusive, so the last item on page N is also the first item on page N+1. Cursor pagination needs an exclusive bound.

Change `pk__lte` to `pk__lt`.

---

## Bug 7 — `processor/utils.py:12–13`

`dot_spacing = 0` crashes with `ValueError: range() arg 3 must not be zero`. Negative values also break the output silently. The validator only checks the type — there's no range check.

Add `if config["dot_spacing"] < 1: raise ValidationError("dot_spacing must be at least 1.")`.

---

## Bug 8 — `processor/templates/processor/presets.html:4` *(Visual)*

The "Your Presets" heading is invisible. The inline style is `font-size: 3px; color: white;` — white text on a white background.

Remove the inline style entirely: `<h1>Your Presets</h1>`.

---

## Bug 9 — `processor/templates/processor/batch_status.html:36` *(Visual)*

After the JS polling update, progress reads as `"50% / 10"`. The JS sets the span to `data.progress + "%"` (a percentage string), but the template has `<span id="progress-text">…</span> / {{ batch.total_images }}` around it, mixing a percentage value with a count denominator.

Remove `/ {{ batch.total_images }}` from the JS-controlled span, or split count and total into separate elements.

---

## Bug 10 — `processor/forms.py:20`

`BatchUploadForm` uses `forms.FileField` for what needs to be a multi-file field. `FileField.clean()` only validates the first file — the rest are silently dropped. The view correctly calls `request.FILES.getlist("images")` to retrieve all files, but by then validation has already ignored everything after file one.

Change `images = forms.FileField(...)` to `images = forms.MultipleFileField(...)` (Django 4.2+).
