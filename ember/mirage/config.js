import Server from 'ember-cli-mirage/server';

import * as Clubs from './route-handlers/clubs';
import * as Notifications from './route-handlers/notifications';
import * as Settings from './route-handlers/settings';
import * as Users from './route-handlers/users';

export default function (config) {
  return new Server({
    ...config,

    routes() {
      this.passthrough('/translations/**');
      this.passthrough('/write-coverage');

      this.get('/api/locale', { locale: 'en' });

      this.post('/api/oauth/revoke', {});

      this.get('/api/version', { version: '0.3.1-test', git_sha: null });
      this.get('/api/changelog', {
        content:
          '# Changelog\\n\\n## [0.3.1] - Unreleased\\n\\n### Added\\n\\n- Test changelog entry\\n- Second test entry\\n',
        latest: {
          title: '0.3.1 — Unreleased',
          items: ['Test changelog entry', 'Second test entry'],
        },
      });

      this.get('/api/privacy', {
        content: '# Privacy Policy\\n\\nTest privacy policy for Philipp Wollschlegel\\n',
      });

      Clubs.register(this);
      Notifications.register(this);
      Settings.register(this);
      Users.register(this);
    },
  });
}
