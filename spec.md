# Project Specification: DC Tag-Bot

## 1. Purpose

By default, mentioning multiple roles in Discord uses **OR** logic (e.g., `@RoleA @RoleB` pings anyone who has *either* Role A *or* Role B). The purpose of this bot is to implement **AND** logic (Intersection Tagging), allowing users to mention only the members who simultaneously hold **all** of the selected roles.

## 2. Functional Requirements

### 2.1 UI/UX: Role Selection Menu

* **Trigger:** The user invokes the function via a slash command (e.g., `/tag-intersection`).
* **Selection Component:** The bot replies with a multi-select component utilizing Discord's native `RoleSelect` menu.
* **Capability:** Users can dynamically select and add multiple roles to the intersection criteria.

### 2.2 Core Logic: Intersection Calculation

* The bot fetches the list of selected roles.
* The bot filters the server's member list to extract only the members where **all** selected roles are present in `member.roles`.
* **Formula:** $\text{Target Members} = \{ m \in \text{Guild Members} \mid \forall r \in \text{Selected Roles}, r \in m.\text{roles} \}$

---

## 3. Execution Flow (Ghost Ping & Clean Notification)

To prevent channel clutter and bypass Discord's character limits, the bot executes the tag using a two-stage messaging process:

### Stage 1: The Ghost Ping (Notification Delivery)

1. **Chunking Mechanism (Character Limit Guardrail):**
* Discord messages are capped at **2000 characters**.
* The bot must aggregate the target member mentions (`<@User_ID>`) and automatically split them into chunks (approx. 70–80 pings per message) if the total length exceeds 2000 characters.


2. **Instant Deletion:**
* The bot sends the chunked mention messages to trigger the desktop/mobile notifications for the targeted users.
* Immediately after sending (within 0.5 seconds), the bot **deletes** these messages.



### Stage 2: The Clean Notification (Context Provider)

1. Right after the ghost pings are deleted, the bot sends a single, clean, concise message (preferably styled as an **Embed**) in the same channel.
2. **Message Content Requirements:**
* **Initiator:** The user who triggered the command (e.g., `Tagged by @Username`).
* **Criteria:** The intersecting roles selected (e.g., Targets: `@RoleA` ∩ `@RoleB`).
* **Status Text:** A short text explaining who was pinged (e.g., *"Successfully notified all members holding all specified roles. The list of tagged users has been cleared from the chat to reduce noise."*).
* *(Optional)* A plaintext list of usernames (un-pinged) for transparency.



---

## 4. Edge Cases & Error Handling

* **Empty Intersection:** If no members match all selected roles, the bot should send an ephemeral error message: *"No users found matching all selected roles."*
* **Permissions:** Only users with specific permissions (e.g., `Manage Roles` or `Mention Everyone`) should be authorized to use this command to prevent spam abuse.
* **Channel Permissions:** The bot must verify that the targeted members have the `View Channel` permission for the current channel; otherwise, the ping will not trigger a notification for them.