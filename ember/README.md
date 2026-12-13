# Skylines

This README outlines the details of collaborating on this Ember application.
A short introduction of this app could easily go here.

## Prerequisites

You will need the following things properly installed on your computer.

* [Git](https://git-scm.com/)
* [Node.js](https://nodejs.org/)
* [Bower](https://bower.io/)
* [Ember CLI](https://ember-cli.com/)
* [Google Chrome](https://google.com/chrome/)
* [Yarn](https://yarnpkg.com/lang/en/)

## Installation

* `git clone <repository-url>` this repository
* change into the new directory
* `yarn install`
* `bower install`

## Running / Development

* `ember serve`
* Visit your app at [http://localhost:4200](http://localhost:4200).
* Visit your tests at [http://localhost:4200/tests](http://localhost:4200/tests).

### Code Generators

Make use of the many generators for code, try `ember help generate` for more details

### Running Tests

* `ember test`
* `ember test --server`

### Building

* `ember build` (development)
* `ember build --watch` (useful for development)
* `ember build --environment production` (production)

### Deploying

Specify what it takes to deploy your app.

## Dependency resolutions (`package.json` `resolutions`)

The pins below force a single hoisted copy of each package because their
dependents request incompatible ranges (per `yarn.lock`); each pinned version
is verified against Ember 3.24 by the test suite. Revisit them with the Ember
upgrade tracked in skylines-project/skylines#2635.

* `@ember/render-modifiers@2.1.0` — `ember-bootstrap@4.3.0` and `ember-popper` want `^1.0.2`, `ember-basic-dropdown`/`ember-flatpickr` want `^2.0.x`; 2.1.0 satisfies the latter and works for all four.
* `ember-element-helper@0.4.0` — `ember-bootstrap` wants `^0.3.1`, `ember-basic-dropdown` wants `^0.5.5`; pinned to the single 0.4.0 copy known to work with Ember 3.24.
* `ember-modifier@2.1.2` — `ember-click-outside`/`ember-ref-bucket` want `^2.1.x`, `ember-style-modifier@0.7.0` wants `^3.0.0`; pinned to 2.1.2 to stay on the 2.x line that Ember 3.24 supports here.
* `ember-style-modifier@0.7.0` — `ember-bootstrap` wants `^0.6.0`, `ember-basic-dropdown` wants `^0.7.0`; 0.7.0 satisfies the latter and works for both.
* `ember-get-config@0.5.0` — `ember-cli-notifications@6.3.4` wants `^0.2.4`, `ember-cli-mirage` accepts `0.2.4 - 0.5.0`; 0.5.0 satisfies the latter.
* `ember-maybe-in-element@2.0.2` — `ember-basic-dropdown` wants `^2.0.3`; pinned to 2.0.2 to stay on the 2.0.x line that works with Ember 3.24.

## Further Reading / Useful Links

* [ember.js](https://emberjs.com/)
* [ember-cli](https://ember-cli.com/)
* Development Browser Extensions
  * [ember inspector for chrome](https://chrome.google.com/webstore/detail/ember-inspector/bmdblncegkenkacieihfhpjfppoconhi)
  * [ember inspector for firefox](https://addons.mozilla.org/en-US/firefox/addon/ember-inspector/)
