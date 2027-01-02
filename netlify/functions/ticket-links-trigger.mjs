// Starts the "Ticket links" GitHub Action each morning, after the gig fetcher (gig-fetcher-trigger.mjs) has saved
// its gigs and before the 7am rebuild.
import { startAction } from "../lib/start-action.mjs";

export default () => startAction("ticket-links.yml", "ticket links");

export const config = { schedule: "41 18 * * *" }; // 18:41 UTC = 5:41am AEDT (4:41am AEST)
