// The first step: take a photo or type a size.
import {$} from './lib.js';
import {icon} from './icons.js';

// A drawing of pliers for the picture of the camera, in mm from their centre
const HALF = [[95, 0], [93, 5], [70, 9], [52, 14], [40, 13], [28, 9], [0, 17], [-40, 27], [-85, 31], [-95, 27], [-94, 20], [-60, 15], [-20, 7], [8, 0]];
export const PLIERS = [...HALF, ...HALF.map(([x, y]) => [x, -y]).reverse()];

export const start = () => `<div class="two">
  <button data-photo>${icon.photo(PLIERS, 6.2)}<b>Take a photo</b><small>Lay your tools on a sheet of paper. Hold the camera straight above, at least 60 cm away, with all four corners in view.</small></button>
  <button data-size>${icon.size(9.5)}<b>Type a size</b><small>For a simple shape, such as a battery, a socket or a circuit board.</small></button></div>`;

// Each field has its name, the size it sets, and its place beside an arrow of the picture: a point in cm and a shift in pixels.
export const BODIES = {
  box:{name:'Box', shape:'rectangle', fields:[['Length', 'length', [8.5, 0, -2.2], 0, 30], ['Width', 'width', [19.2, 5, 0], 84, 16], ['Height', 'thickness', [-2.2, 0, 3], -78, 0]]},
  round:{name:'Round', shape:'circle', fields:[['Diameter', 'length', [6.5, 6.5, 7], 0, -92], ['Height', 'thickness', [-3.7, 0, 3.5], -78, 0]]},
  hex:{name:'Hexagon', shape:'hexagon', fields:[['Across the flats', 'length', [7, 7, 7], 0, -70], ['Height', 'thickness', [-3.7, 0, 3.5], -78, 0]]},
};

export function sizes(body, typed) {
  const beside = innerWidth < 981 ? 60 : 230, k = Math.min(17, ($('#stage').clientWidth - beside) / 26);
  const picture = icon.shape(body, k).replace('class="product"', 'class="product" style="max-width:none"');
  const [x0, y0] = picture.match(/viewBox="([^"]+)"/)[1].split(' ').map(Number);
  const field = ([name, key, at, dx, dy]) => {
    const [x, y] = icon.at(...at);
    return `<label style="left:${(x - x0) * k + dx}px;top:${(y - y0) * k + dy}px"><input type="number" data-size="${key}" min="0.1" step="any"
      value="${typed[key] ?? ''}" aria-label="${name} in mm"> mm<small>${name}</small></label>`;
  };
  const choice = ([id, {name}]) => `<button type="button" data-body="${id}" aria-pressed="${id === body}" class="pic">${icon.shape(id, 3.4)}<span>${name}</span></button>`;
  return `<form><div class="row" role="group" aria-label="Shape">${Object.entries(BODIES).map(choice).join('')}</div>
    <div class="around">${picture}${BODIES[body].fields.map(field).join('')}</div><button class="main" data-place>Place it</button></form>`;
}
