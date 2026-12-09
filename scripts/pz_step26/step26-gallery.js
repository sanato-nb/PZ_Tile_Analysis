'use strict';

const filter = document.querySelector('#filter');
const count = document.querySelector('#count');
const gallery = document.querySelector('#gallery');

function render(files) {
    const query = filter.value.trim().toLowerCase();
    const matches = files.filter(file => [file.label, file.original_path, file.version].join(' ').toLowerCase().includes(query));
    gallery.replaceChildren();
    count.textContent = `${matches.length.toLocaleString()}개 자료`;
    for (const file of matches) {
        const item = document.createElement('li');
        const link = document.createElement('a');
        link.href = '/assets/' + file.asset_path.split('/').map(encodeURIComponent).join('/');
        link.textContent = file.original_path;
        item.append(link, ' · ' + file.label + (file.linked_entries ? ` · 항목 참조 ${file.linked_entries}건` : ' · 자료 단위'));
        gallery.append(item);
    }
}

async function load() {
    try {
        const response = await fetch('/step26-gallery.json');
        if (!response.ok) throw Error(response.status);
        const files = await response.json();
        filter.addEventListener('input', () => render(files));
        render(files);
    } catch {
        count.textContent = '시각 연구 자료 목록을 열 수 없습니다.';
    }
}
load();
