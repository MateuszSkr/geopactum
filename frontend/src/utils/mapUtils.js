export const MAX_SCALE = 5;

export const clamp = (v, min, max) => Math.max(min, Math.min(max, v));

export const clampPosition = (pos, scale, stageWidth, stageHeight) => {
  const mapWidth = stageWidth * scale;
  const mapHeight = stageHeight * scale;
  const minX = Math.min(0, stageWidth - mapWidth);
  const minY = Math.min(0, stageHeight - mapHeight);
  const maxX = 0;
  const maxY = 0;
  return {
    x: clamp(pos.x, minX, maxX),
    y: clamp(pos.y, minY, maxY),
  };
};
