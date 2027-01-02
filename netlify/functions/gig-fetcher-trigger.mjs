// Starts the gig fetcher (the "Gig fetcher" GitHub Action) before each of the day's two rebuilds. It takes 30 to 45
// minutes, so its gigs make the 7am (daily-rebuild.mjs) and 6:30pm (evening-rebuild.mjs) updates.
import { startAction } from "../lib/start-action.mjs";

export default () => startAction("gig-fetcher.yml", "gig fetcher");

export const config = { schedule: "23 2,17 * * *" }; // 17:23 and 2:23 UTC = 4:23am and 1:23pm AEDT (3:23am/12:23pm AEST)
