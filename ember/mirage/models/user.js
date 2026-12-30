import { Model, belongsTo } from 'ember-cli-mirage';

export default Model.extend({
  club: belongsTo({ inverse: null }),
});
