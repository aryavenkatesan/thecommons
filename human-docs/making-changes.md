# Making changes with Claude

For whoever looks after The Commons day to day. You don't need to read code to use this page.

## How it works

Open the project in Claude Code and say what you want in ordinary words. Claude picks up the project's rules by itself, makes the change on a separate copy (a "branch"), and opens a pull request. **Nothing reaches the live site until you merge that pull request.** Merging puts it live within a few minutes.

## Common jobs

| You want to | Say something like | Good to know |
|---|---|---|
| Change wording or looks | "On the About page, change the first paragraph to…" | Ask to see it before and after. |
| Let the extension fill in a new calendar | "Add this calendar to broadcast: *link to its submit-an-event page*" | Calendars that need a login can't be added yet. The extension also has to be uploaded to the Chrome Web Store afterwards. |
| Collect events from a new website | "Add this as an event source: *link*" | This is the opposite direction: events coming in. |
| Store something new about users | "Add an optional phone number to profiles" | Existing accounts start with it empty. The database update happens by itself when you merge. |
| Put finished work live | "Ship this" | Claude runs the checks and asks before merging. |
| Undo something | "The last change broke the home page, revert it" | Undo first, work out why later. |

## When Claude asks permission

Claude stops and asks before touching sign-in, live server settings, passwords, or anything that deletes data. If you asked for a wording change and see one of those questions, **say no** and ask Claude why it needs that.

It will also refuse to push straight to the live site or to rewrite an old database change. Both have a safer way, and it will use that instead.

## Before you merge

- The pull request has a green tick. If it's red, tell Claude "the checks failed, please fix them".
- The description matches what you asked for.
- You have looked at the change yourself, if it's something you can see.

Take extra care, and ask someone technical if you can, when the description mentions a **migration**, **sign-in** or **deploy**.

## Habits that help

- Ask for one thing at a time, and start a new conversation for each.
- If Claude suggests removing or loosening a test so that the checks pass, say no.
- Never paste passwords or keys into a chat. They belong in the `.env` files, which stay on your computer.
- If you're unsure, ask: "Explain what this will change on the live site, in plain language."

Setting up a new computer is covered in [local-setup.md](local-setup.md), and that part is easier with someone technical beside you.
