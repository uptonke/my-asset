export const profiles = {
  'low-none-off':'快速',
  'medium-medium-low':'標準',
  'high-high-high':'深度',
};
export const limits = [
  { low:1024, medium:3584, high:4352 },
  { none:512, low:1024, medium:1536, high:2048 },
  { off:1024, low:1664, medium:1792, high:1920 },
];
export const levels = { none:'無', off:'關閉', low:'低', medium:'中', high:'高' };

export function validDepth(depth) {
  if (typeof depth !== 'string') return false;
  const values = depth.split('-');
  return values.length === 3 && values.every((v,i)=>Object.hasOwn(limits[i],v));
}
