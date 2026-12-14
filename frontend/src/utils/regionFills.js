/**
 * Pure helpers to derive and update `regionFills` (regionId -> owner user_color) map.
 */
export const computeRegionFillsFromState = (regionsData, playersData, baseFills = {}) => {
  const next = { ...(Array.isArray(baseFills) ? {} : baseFills) };
  Object.entries(regionsData || {}).forEach(([regionId, regionData]) => {
    const ownerId = regionData?.owner_frontend_id;
    if (ownerId && ownerId !== "None") {
      const playerColor = playersData?.[ownerId]?.user_color;
      if (playerColor) {
        next[regionId] = playerColor;
      }
    } else if (ownerId === null || ownerId === "None") {
      delete next[regionId];
      delete next[String(regionId)];
    }
  });
  return next;
};

export const applySingleRegionFill = (currentFills, regionId, userColor, isSingle = false) => {
  const next = { ...(Array.isArray(currentFills) ? {} : currentFills) };
  if (!userColor) {
    delete next[regionId];
    delete next[String(regionId)];
    return next;
  }
  if (isSingle) {
    for (const [rId, color] of Object.entries(next)) {
      if (color === userColor && String(rId) !== String(regionId)) {
        delete next[rId];
      }
    }
  }
  next[regionId] = userColor;
  return next;
};

