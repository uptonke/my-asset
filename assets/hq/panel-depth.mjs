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
export const expanded = [
  { low:1024, medium:6144, high:8192 },
  { none:512, low:1024, medium:2048, high:3072 },
  { off:1024, low:3072, medium:3584, high:4096 },
  { low:2048, medium:8192, high:10240 },
  { none:1024, low:1536, medium:3072, high:4096 },
  { off:1536, low:4096, medium:4608, high:5120 },
];
export const levels = { none:'無', off:'關閉', low:'低', medium:'中', high:'高' };

export function validDepth(depth) {
  if (typeof depth !== 'string') return false;
  const values = depth.split('-');
  return values.length === 3 && values.every((v,i)=>Object.hasOwn(limits[i],v));
}
