import assert from 'node:assert/strict';
import { test } from 'node:test';
import { builtinIcons, chosenIcon, iconForTags } from '../src/utils/postIcons.ts';

test('the author-selected icon takes precedence over the tags', () => {
    for (const key of Object.keys(builtinIcons)) {
        assert.equal(chosenIcon('builtin:' + key, ['k8s', 'Homelab']), key);
    }
});

test('missing or failed images use the closest tag match, then a neutral default', () => {
    assert.equal(iconForTags(['K8S', 'Homelab', 'Ceph']), 'server');
    assert.equal(iconForTags(['Kubernetes', 'Hyper-V']), 'monitor');
    assert.equal(chosenIcon('icon:3', ['MLOps']), 'chip');
    assert.equal(chosenIcon('image:/uploads/images/missing.gif', ['Dev', 'WebRTC']), 'camera');
    assert.equal(chosenIcon(undefined, ['LLM']), 'bot');
    assert.equal(chosenIcon('builtin:constructor', []), 'cat');
    assert.equal(chosenIcon(null, []), 'cat');
});
