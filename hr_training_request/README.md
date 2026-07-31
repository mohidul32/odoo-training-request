
 HR Training Request

Odoo module that lets employees request external training or certifications and
routes each request through their manager and then through HR.

**Odoo version:** 18.0 Community (tested on Python 3.12 / PostgreSQL 16).

## Installation

```bash
# from the Odoo source folder
./odoo-bin -c odoo.conf -d training_db -i hr_training_request --without-demo=False
```

The module depends only on `hr`. The demo data creates three logins whose
password equals their login:

| Login   | Name        | Role                     |
|---------|-------------|--------------------------|
| `sarah` | Sarah Chen  | Training Requester       |
| `james` | James Patel | Training Manager Approver (Sarah's manager) |
| `dana`  | Dana Okafor | Training HR Approver     |

Demo also ships Priya Raman, an employee outside James' team with no linked
user, and five requests. The row counts each login lands on are what make the
three record rules visible:

| Login   | Rows | Why |
|---------|------|-----|
| `sarah` | 3    | her own requests only |
| `james` | 4    | his own request + Sarah's three |
| `dana`  | 5    | everything, including Priya's |

Sarah's three requests sit in `draft`, `submitted` and `manager_approved`, so
each role has something to act on straight after install.

## Security group hierarchy

The three groups sit in one `Training` category and form a single chain, so the
user form renders them as one selection field and each level inherits the one
below it:

```
base.group_user
  └── Training Requester              (create + follow up own requests)
        └── Training Manager Approver (approve/reject direct reports)
              └── Training HR Approver (final approval, sees everything)
```

**Why a chain rather than three independent groups?** A manager is also an
employee who requests training, and an HR approver needs to read everything a
manager can read. Chaining means those rights are declared once. It also makes
the record rules compose correctly: rules attached to groups are OR-ed for a
user holding several of them, so each level automatically widens the level
below.

### Access rights (`ir.model.access.csv`)

| Group            | read | write | create | unlink |
|------------------|------|-------|--------|--------|
| Requester        | ✔    | ✔     | ✔      |        |
| Manager Approver | ✔    | ✔     |        |        |
| HR Approver      | ✔    | ✔     | ✔      | ✔      |

Requesters cannot delete: a request they no longer want is cancelled, which
keeps the audit trail. Manager Approvers get no `create`/`unlink` of their own —
they already have both through the Requester group they imply, except `unlink`,
which stays with HR.

### Record rules (row level)

| Rule | Group | Domain |
|------|-------|--------|
| own requests | Requester | `[('employee_id.user_id', '=', user.id)]` |
| own + direct reports | Manager Approver | `['|', ('employee_id.user_id','=',user.id), ('manager_id.user_id','=',user.id)]` |
| all requests | HR Approver | `[(1, '=', 1)]` |
| multi-company | *global* | `['|', ('company_id','=',False), ('company_id','in',company_ids)]` |

The multi-company rule has no group, so it is AND-ed with all of the above and
keeps even the HR Approver inside the companies they are allowed in.

`manager_id` is a **stored** related field on `employee_id.parent_id`
specifically because a non-stored related field is not searchable and could not
be used in the manager rule domain.

## State machine

```
draft ──submit──▶ submitted ──manager approve──▶ manager_approved ──final approve──▶ hr_approved
  │                   │                                │
  │                   ├──manager reject──▶ rejected ◀──┴──hr reject
  └──cancel───────────┴──cancel──▶ cancelled
```

| Transition | Who |
|------------|-----|
| `draft → submitted` | the request owner only |
| `draft/submitted → cancelled` | the request owner only |
| `submitted → manager_approved / rejected` | the employee's manager, or any Training Manager Approver |
| `manager_approved → hr_approved / rejected` | Training HR Approver only |

### How illegal jumps are blocked

The `groups=` and `invisible=` attributes in the form view are UI convenience
only. The real enforcement lives in Python:

* Every button method calls `_ensure_state()` (is this transition legal from the
  current status?) and a role guard — `_ensure_owner()`,
  `_ensure_manager_approver()` or `_ensure_hr_approver()`.
* `state` is never written directly. `_set_state()` writes it with the context
  key `training_state_transition`, and `write()` raises a `UserError` for any
  status change that does not carry that key. So `write({'state': 'hr_approved'})`
  from XML-RPC or `odoo shell` is rejected the same way it is in the UI.
* `write()` also refuses to change the request data fields (`cost`,
  `justification`, dates, course, provider, employee) once the record has left
  `draft` — the view-level `readonly` has a backend counterpart.

### Field-level visibility

`hr_notes` is declared with `groups="hr_training_request.group_training_hr_approver"`
on the **field definition**, not just on the notebook page. The ORM then strips
it from `read()` and `write()` for anybody outside the group, so it is invisible
in the form view, in the list view, and over RPC alike.

## `hr.employee` extension

`training_request_count` counts the employee's requests with a single
`_read_group`, and the smart button opens them with the domain
`[('employee_id', '=', id)]`. No `sudo()` anywhere: the count is deliberately
computed with the reader's own rights so that the number on the button always
matches what the button actually opens.

## Assumptions

* **`end_date` must be strictly after `start_date`.** The spec says "after", so a
  single-day training has to be entered as start = day, end = day + 1. If real
  users complained about this, `>=` would be the friendlier rule.
* **Negative cost is only blocked on submission**, again following the spec
  wording. A negative value can sit in a draft; it cannot be submitted.
* **All request data fields lock after draft**, not just `cost` and
  `justification`. Locking the cost while leaving the course name editable at
  the `hr_approved` stage would have been an obvious hole.
* **HR Approver inherits Manager Approver.** A consequence is that HR can also
  act at the `submitted` stage. That is intentional — it lets HR unblock a
  request whose manager has left — but it is a design choice, not a requirement.
* **A Manager Approver may approve their own submitted request.** The spec
  allows "the employee's manager *or* someone in the Manager Approver group", so
  no self-approval check was added. In a real deployment I would add one.
* **The HR notes tab is present but locked for Employees and Managers.** §4
  describes the tab as "locked" in the Employee and Manager wireframes, while
  §2.4 says those roles "cannot see or edit" the field. I read the two together
  as: the tab exists, the *content* does not. So the notebook page is visible to
  everyone and shows a "restricted to Training HR Approvers" line, while
  `hr_notes` itself carries `groups=` on its **field definition**, so the ORM
  strips it before it ever reaches the view. A requester's form arch contains
  the page and no `hr_notes` field node at all, and `read(['hr_notes'])` over RPC
  raises `AccessError`. Putting the restriction on the page instead of the field
  would have produced the same screen while leaving the data readable over RPC.
* **No request reference/sequence field.** The wireframes show `TR0001`, but no
  such field is listed in the model spec, so `course_name` is the record name.
* **`mail.thread` was not added.** It is listed as a bonus, and the assignment
  asks for exactly the scope described.

## What I would improve with more time

* **Automated tests.** A `TransactionCase` per role asserting that each illegal
  transition raises, that the record rules return the expected row counts, and
  that `hr_notes` is absent from `read()` for a requester. This is the first
  thing I would add — the security claims above are currently verified by hand.
* **Chatter and tracking** (`mail.thread`, `tracking=True` on `state`) so every
  approval is logged with who and when, plus an activity for the approver.
* **A rejection reason** captured through a wizard, so "rejected" carries the
  why, and the requester can reset to draft and resubmit.
* **Approval delegation** for when a manager is on leave, and a real budget
  check against a per-department training budget.
* **Multi-company hardening**: `check_company=True` on `employee_id` and a test
  covering a user active in two companies.
