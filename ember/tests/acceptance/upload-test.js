import { visit, currentURL, click, triggerEvent, settled, waitFor, fillIn } from '@ember/test-helpers';
import { module, test } from 'qunit';

import { defer } from 'rsvp';

import { Response } from 'ember-cli-mirage';
import { t } from 'ember-intl/test-support';
import { authenticateSession } from 'ember-simple-auth/test-support';

import * as MockFlight from 'skylines/mirage/vcr/flights/87296';
import { IGC } from 'skylines/mirage/vcr/flights/94bf14k1';

import { setupApplicationTest } from '../test-helpers';
import { authenticateAs } from '../test-helpers/auth';

const successfulUploadResponse = {
  club_members: [],
  aircraft_models: [],
  results: [
    {
      status: 0,
      flight: {
        pilotName: null,
        takeoffAirport: null,
        registration: 'LY-KDR',
        speed: 30.63035019455253,
        id: 87296,
        privacyLevel: 2,
        takeoffTime: '2011-06-18T09:11:23+00:00',
        score: 9.073321994774085,
        scoreEndTime: '2011-06-18T09:15:40+00:00',
        copilot: null,
        timeCreated: '2020-07-12T12:34:56+00:00',
        scoreStartTime: '2011-06-18T09:11:23+00:00',
        club: null,
        scoreDate: '2011-06-18T09:11:23',
        landingTime: '2011-06-18T09:15:40+00:00',
        rawScore: 9.073321994774085,
        copilotName: null,
        pilot: null,
        distance: 7872,
        igcFile: {
          date: '2011-06-18',
          model: 'ASK13',
          registration: 'LY-KDR',
          competitionId: null,
          filename: '94bf14k1.igc',
        },
        landingAirport: null,
        triangleDistance: 4003,
        model: null,
        competitionId: null,
      },
      name: '94bf14k1.igc',
      trace: {
        barogram_h:
          'yG?K@?????????????????????????????????????D?????EEEEIEKOIMSMIKOUWKOOOGUIEg@c@SUEKIKEEKI[]_@a@WSGYQk@',
        igc_end_time: '2011-06-18T09:15:40+00:00',
        enl: '??????????????????????????????????????????????????????????????????????????????????????????????',
        elevations_h:
          'n}@?????????????????????????????????????????????????????????????????????????????????????????????',
        igc_start_time: '2011-06-18T09:07:49+00:00',
        barogram_t: 'ie_AIIIIIIIIIIIIIIKIIIIKIKIIIIIIIIIIIIIIIKIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIIMIIIIIIIIIIIIIIIIIIIIII',
      },
      airspaces: [],
    },
  ],
};

module('Acceptance | flight upload', function (hooks) {
  setupApplicationTest(hooks);

  test('flights can be uploaded', async function (assert) {
    let user = this.server.create('user', {
      firstName: 'John',
      lastName: 'Doe',
    });

    await authenticateAs(user);

    let deferredRequest = defer();
    let deferredResponse = defer();
    this.server.post('/api/flights/upload/', (schema, request) => {
      deferredRequest.resolve(request);
      return deferredResponse.promise;
    });

    this.server.post('/api/flights/upload/verify', {});

    this.server.get('/api/flights/87296/json', MockFlight.JSON);
    this.server.get('/api/flights/87296', MockFlight.EXTENDED);

    await visit('/flights/upload');
    assert.equal(currentURL(), '/flights/upload');
    assert.dom('[data-test-files]').isEnabled();
    assert.dom('[data-test-pilot] .ember-power-select-trigger').doesNotHaveAria('disabled');
    assert.dom('[data-test-submit-button]').isDisabled().hasText(t('upload'));

    let file = new File([IGC], '94bf14k1.igc', { type: 'text/plain' });
    await triggerEvent('[data-test-files]', 'change', { files: [file] });
    assert.dom('[data-test-submit-button]').isEnabled().hasText(t('upload'));

    click('[data-test-submit-button]');
    await waitFor('[data-test-upload-form="uploading"]');
    assert.dom('[data-test-files]').isDisabled();
    assert.dom('[data-test-pilot] .ember-power-select-trigger').hasAria('disabled', 'true');
    assert.dom('[data-test-submit-button]').isDisabled().hasText(t('uploading'));

    let request = await deferredRequest.promise;
    let formData = request.requestBody;
    assert.deepEqual(new Set(formData.keys()), new Set(['files', 'pilotId', 'pilotName']), 'Unexpected FormData keys');
    assert.ok(formData.get('files') instanceof File);
    assert.equal(formData.get('pilotId'), user.id);
    assert.equal(formData.get('pilotName'), '');

    deferredResponse.resolve(successfulUploadResponse);
    await settled();
    assert.equal(currentURL(), '/flights/upload');

    await click('[data-test-publish-button]');
    assert.equal(currentURL(), '/flights/87296');
  });

  test('flights can be uploaded to WeGlide', async function (assert) {
    let user = this.server.create('user', {
      firstName: 'John',
      lastName: 'Doe',
    });

    await authenticateAs(user);

    let deferredRequest = defer();
    let deferredResponse = defer();
    this.server.post('/api/flights/upload/', (schema, request) => {
      deferredRequest.resolve(request);
      return deferredResponse.promise;
    });

    await visit('/flights/upload');
    assert.equal(currentURL(), '/flights/upload');
    assert.dom('[data-test-upload-to-weglide-checkbox]').isNotChecked().isNotDisabled();
    assert.dom('[data-test-weglide-user-id] input').doesNotExist();
    assert.dom('[data-test-weglide-birthday]').doesNotExist();

    let file = new File([IGC], '94bf14k1.igc', { type: 'text/plain' });
    await triggerEvent('[data-test-files]', 'change', { files: [file] });
    assert.dom('[data-test-submit-button]').isEnabled().hasText(t('upload'));

    await click('[data-test-upload-to-weglide-checkbox]');
    assert.dom('[data-test-upload-to-weglide-checkbox]').isChecked().isNotDisabled();
    assert.dom('[data-test-weglide-user-id] input').hasValue('');
    assert.dom('[data-test-weglide-birthday]').hasValue('');
    assert.dom('[data-test-submit-button]').isDisabled();

    await fillIn('[data-test-weglide-user-id] input', '123');
    assert.dom('[data-test-submit-button]').isDisabled();

    await fillIn('[data-test-weglide-birthday]', '2000-04-03');
    assert.dom('[data-test-submit-button]').isEnabled();

    click('[data-test-submit-button]');
    await waitFor('[data-test-upload-form="uploading"]');
    assert.dom('[data-test-upload-to-weglide-checkbox]').isDisabled();
    assert.dom('[data-test-weglide-user-id] input').isDisabled();
    assert.dom('[data-test-weglide-birthday]').isDisabled();
    assert.dom('[data-test-submit-button]').isDisabled();

    let request = await deferredRequest.promise;
    let formData = request.requestBody;
    assert.deepEqual(
      new Set(formData.keys()),
      new Set(['files', 'pilotId', 'pilotName', 'weglideUserId', 'weglideBirthday']),
      'Unexpected FormData keys',
    );
    assert.ok(formData.get('files') instanceof File);
    assert.equal(formData.get('pilotId'), user.id);
    assert.equal(formData.get('pilotName'), '');
    assert.equal(formData.get('weglideUserId'), '123');
    assert.equal(formData.get('weglideBirthday'), '2000-04-03');

    deferredResponse.resolve(successfulUploadResponse);
    await settled();
    assert.equal(currentURL(), '/flights/upload');
  });

  test('unauthenticated visit redirects to the login page', async function (assert) {
    await visit('/flights/upload');
    assert.equal(currentURL(), '/login');
  });

  test('pilot is selectable and selected by default when account settings load late', async function (assert) {
    let user = this.server.create('user', {
      firstName: 'John',
      lastName: 'Doe',
    });

    // Authenticate without loading account settings, simulating a slow OAuth
    // token restore where `/api/settings` arrives after the page has rendered.
    this.server.create('mirage-session', { user });
    await authenticateSession();

    await visit('/flights/upload');
    assert.equal(currentURL(), '/flights/upload');

    // Before settings arrive, pilotId is undefined (not null): the pilot name
    // input must be visible so an upload can never dead-end in a 422.
    assert.dom('[data-test-pilot-name] input.form-control').exists({ count: 1 });

    // ...and the dropdown must not contain a blank option.
    await click('[data-test-pilot] .ember-power-select-trigger');
    assert.dom('.ember-power-select-option').exists({ count: 1 });
    assert.dom('.ember-power-select-option').hasText(`[${t('unknown-or-other-person')}]`);
    await click('[data-test-pilot] .ember-power-select-trigger');

    await this.owner.lookup('service:account').loadSettings();
    await settled();

    assert.dom('[data-test-pilot-name] input.form-control').doesNotExist();
    assert.dom('input[name=pilotId]').hasValue(String(user.id));
    assert.dom('[data-test-pilot] .ember-power-select-selected-item').hasText('John Doe');

    await click('[data-test-pilot] .ember-power-select-trigger');
    assert.dom('.ember-power-select-option').exists({ count: 2 });
    assert.dom('.ember-power-select-option:nth-child(2)').hasText('John Doe');
  });

  test('publish errors are displayed', async function (assert) {
    let user = this.server.create('user', {
      firstName: 'John',
      lastName: 'Doe',
    });

    await authenticateAs(user);

    this.server.post('/api/flights/upload/', () => successfulUploadResponse);
    this.server.post('/api/flights/upload/verify', () => new Response(422, {}, { error: 'invalid-times' }));

    await visit('/flights/upload');

    let file = new File([IGC], '94bf14k1.igc', { type: 'text/plain' });
    await triggerEvent('[data-test-files]', 'change', { files: [file] });
    await click('[data-test-submit-button]');
    await waitFor('[data-test-publish-button]');

    await click('[data-test-publish-button]');
    await settled();

    assert.equal(currentURL(), '/flights/upload');
    assert.dom('[data-test-publish-error]').exists();
  });

  test('nav upload button returns from a duplicate result to the form', async function (assert) {
    let user = this.server.create('user', {
      firstName: 'John',
      lastName: 'Doe',
    });

    await authenticateAs(user);

    // the backend reports the file as a duplicate of an existing flight
    this.server.post('/api/flights/upload/', () => ({
      club_members: [],
      aircraft_models: [],
      results: [
        {
          status: 1,
          flight: { id: 87296 },
          name: '94bf14k1.igc',
          trace: null,
          airspaces: [],
        },
      ],
    }));

    await visit('/flights/upload');

    let file = new File([IGC], '94bf14k1.igc', { type: 'text/plain' });
    await triggerEvent('[data-test-files]', 'change', { files: [file] });
    await click('[data-test-submit-button]');
    await waitFor('.label-warning');

    assert.dom('.label-warning').includesText(t('duplicate-file'));
    assert.dom('[data-test-files]').doesNotExist();
    assert.dom('[data-test-publish-button]').doesNotExist();

    // clicking the nav-bar Upload button while already on the upload route
    // must clear the result and bring back the form
    await click('a[href="/flights/upload"]');
    await settled();

    assert.equal(currentURL(), '/flights/upload');
    assert.dom('[data-test-files]').exists();
  });
});
