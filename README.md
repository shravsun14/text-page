# Text Page

A small static writing page with a dark navy and blue interface. Text is saved in the current browser with `localStorage`; nothing is sent to an application server. The page can also download the current note as a `.txt` file.

## Run

Open `index.html` in a browser or publish this folder with any static hosting provider. Tailwind utility styles are loaded from the Tailwind CDN, so the first load needs an internet connection. The additional `styles.css` file supplies the page background and small custom details.

The former image-to-text OCR page has been removed. `/plain-text/` remains as a redirect for links to the old writing page.

## Privacy

The saved note is stored in browser local storage under the key `textContent`. Clearing browser data or using another browser/device will not transfer the note. Do not put sensitive notes on a shared browser profile.

## Credits

Coded by Shravan Sundar.
