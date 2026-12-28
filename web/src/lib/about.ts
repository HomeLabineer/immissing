/** From server/pyproject.toml, read when the panel is built (see vite.config.ts) */
export const version: string = __IMMISSING_VERSION__;
export const contactEmail = 'hello@homelabineer.com';
export const links = {
  source: 'https://github.com/HomeLabineer/immissing',
  issues: 'https://github.com/HomeLabineer/immissing/issues',
  license: 'https://github.com/HomeLabineer/immissing/blob/main/LICENSE',
  tip: 'https://ko-fi.com/homelabineer',
};

/** What the diagnostics report looks like, for the preview with made-up people */
export const demoReport = `immissing ${version}, Immich 4.0.1
Python 3.13.9, Linux x86_64, SQLite 3.46.1, fastapi 0.168.4, httpx 0.29.0, apprise 2.4.0, uvicorn 0.58.0
Local time UTC+01:00, database version 3
Daily update check off, newest version seen none

IMMICH
  set up: yes, address uses http
  key from a secret file: no, address from the environment: no
  last check 4 min ago, checks every 15 min
  problem: none

CHANNELS
  email 1, on, security starttls, port 587, reaches the admin, last test worked 12 days ago
  discord 2, off, not for the admin, last test failed 3 days ago

PEOPLE
  9 in Immich, 1 watched
  Person 1: last upload 6 days ago, clock from 6 days ago, watched since 20 days ago
    messages sent this silence 1, last 23 h ago, reconnected never (step 0)
    phones 1 signed in, 0 signed out, last contact 6 days ago, app 4.0.1, browsers 1
    own channels: email 1 verified

LAST SENDING ERRORS
  3 days ago, test by discord, attempt 1: [host] refused the message (404)
`;
