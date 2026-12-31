import Service from '@ember/service';
import { tracked } from '@glimmer/tracking';

export default class SearchTextService extends Service {
  @tracked text = null;
}
