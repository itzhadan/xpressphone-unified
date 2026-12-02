# Expresphone repair intake

The home page offers a WhatsApp repair button that opens the existing bot at
the number documented on `website/bot.html`. It prefills the bot's existing
“פתיחת פנייה” command. There is also a footer link to the owner-private CRM.

The bot queues each saved repair request in the same SQLite transaction. It
sends the repair ID, name, callback phone, model, fault, and optional address to
the private CRM. The Site deduplicates by bot repair ID and matches customers
by normalized phone. The intake is one way and does not synchronize payments
or later repair status changes back to the bot.

## Deploy

1. Deploy `website/` to the hosting project for expresphone.com. If the project
   already publishes from this repository, publish the commit on its normal
   deployment branch.
2. Deploy the updated `server/walev/bot/app.py` and `crm_repair_sync.py` together to
   the running bot. Use the **existing** SQLite database and service settings.
3. Set `CRM_SITES_BEARER` in the bot's private runtime configuration to the
   service-access bearer for this specific private Site. Keep it out of Git and
   public pages. The current app also reads its existing, untracked
   `bot_secrets.json` for environment defaults.
4. Restart the bot. Set a periodic job under the same account and environment
   as the bot, using the same working directory, database and interpreter:

   ```sh
   python -c 'from app import db; from crm_repair_sync import flush_pending; flush_pending(db)'
   ```

   Run once per minute for quick retry after a network outage. Failure to sync
   does not prevent the bot from acknowledging or storing the repair.
5. From the live website click “פתיחת פנייה בוואטסאפ”, finish the bot conversation
   and confirm that the repair appears in the CRM with the same number
   prefixed by `WA-`. A retry for the same repair does not add a second ticket.

Existing repair records are not backfilled by this change.
