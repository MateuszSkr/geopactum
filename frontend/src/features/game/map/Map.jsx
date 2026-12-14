// Showcase sample: react-konva + d3-geo interactive map viewport (pinch-to-zoom, wheel throttling, bounding-box clamping).
// Note: layer components (layers/), gameStore, and map.json are omitted in this public showcase repository.
import { Stage, Layer } from "react-konva";
import Konva from "konva";
import { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";

Konva.dragDistance = 6;
import { geoMercator, geoPath } from "d3-geo";
import { MAX_SCALE, clamp, clampPosition } from "@/utils/mapUtils";
import GameplayLayer from "./layers/GameplayLayer";
import RegionSelectionLayer from "./layers/RegionSelectionLayer";
import { Users, Coins, Shield } from "lucide-react";
import { useGameStore } from "@/store/gameStore";
import { calculateRegionDisposableIncome } from "@/utils/gameUtils";

const MapTooltip = memo(function MapTooltip({
  hoveredRegionId,
  regionCentroid,
  regionById,
  regionsData,
  playersData,
  userActions,
  scale,
  pos,
  dimensions,
}) {
  if (!hoveredRegionId) return null;
  const centroid = regionCentroid.get(hoveredRegionId);
  if (!centroid) return null;

  const screenX = centroid[0] * scale + pos.x;
  const screenY = centroid[1] * scale + pos.y;
  const isNearTop = screenY < 240 || (dimensions.height > 0 && screenY < dimensions.height * 0.42);
  const clampedX = dimensions.width > 0 ? clamp(screenX, 100, Math.max(100, dimensions.width - 100)) : screenX;
  const regionInfo = regionById.get(hoveredRegionId) || regionById.get(String(hoveredRegionId));
  const regionData = regionsData?.[hoveredRegionId];

  const dispIncome = calculateRegionDisposableIncome(
    regionData,
    playersData,
    userActions,
    hoveredRegionId
  );

  const units = regionData?.army_data?.units;
  const hasUnitsObj = Boolean(units && typeof units === "object");
  const frontline = hasUnitsObj ? (units.frontline || 0) : 0;
  const support = hasUnitsObj ? (units.support || 0) : 0;
  const backline = hasUnitsObj ? (units.backline || 0) : 0;
  const totalUnits = frontline + support + backline;

  return (
    <div
      className="pointer-events-none absolute z-50 bg-[#06080a]/95 text-slate-300 p-3 rounded-lg border border-slate-700 shadow-[0_4px_20px_rgba(0,0,0,0.6)] font-mono flex flex-col gap-2 min-w-[180px] transition-all duration-100 ease-linear"
      style={{
        left: clampedX,
        top: isNearTop ? screenY + 15 : screenY - 15,
        transform: isNearTop ? "translate(-50%, 0)" : "translate(-50%, -100%)",
      }}
    >
      <div className="border-b border-slate-700/80 pb-1 mb-1">
        <div className="text-amber-500 font-bold uppercase tracking-widest text-xs">
          {regionInfo?.name || "Region"}
        </div>
      </div>

      <div className="flex flex-col gap-1.5">
        <div className="flex justify-between items-center text-[11px]">
          <div className="flex items-center gap-1.5 text-blue-400/80"><Users size={12} /> <span className="text-slate-400">Populacja</span></div>
          <span className="text-slate-200">
            {regionData?.population_data?.population?.toLocaleString() || "Brak"}
          </span>
        </div>

        <div className="flex justify-between items-center text-[11px]">
          <div className="flex items-center gap-1.5 text-emerald-400/80"><Coins size={12} /> <span className="text-slate-400">Dochód</span></div>
          <span className="text-slate-200">
            {dispIncome === null || dispIncome === undefined
              ? "?"
              : dispIncome < 0
                ? `-$${Math.abs(dispIncome).toLocaleString()}`
                : `$${dispIncome.toLocaleString()}`}
          </span>
        </div>

        {!hasUnitsObj ? (
          <div className="flex justify-between items-center text-[11px]">
            <div className="flex items-center gap-1.5 text-red-400/80"><Shield size={12} /> <span className="text-slate-400">Garnizon</span></div>
            <span className="text-slate-200">
              {units !== undefined ? String(units) : "?"}
            </span>
          </div>
        ) : (
          <div className="flex flex-col gap-1 mt-1 border-t border-slate-700/50 pt-1.5">
            <div className="flex justify-between items-center text-[11px] mb-0.5">
              <div className="flex items-center gap-1.5 text-red-400"><Shield size={12} /> <span className="text-slate-300 font-semibold">Garnizon</span></div>
              <span className="text-slate-200 font-bold">{totalUnits.toLocaleString()}</span>
            </div>

            {totalUnits > 0 && (
              <div className="flex flex-col gap-0.5 pl-4 border-l border-red-900/30 ml-1.5">
                {frontline > 0 && (
                  <div className="flex justify-between items-center text-[10px]">
                    <span className="text-slate-400">Frontline</span>
                    <span className="text-slate-300">{frontline.toLocaleString()}</span>
                  </div>
                )}
                {support > 0 && (
                  <div className="flex justify-between items-center text-[10px]">
                    <span className="text-slate-400">Support</span>
                    <span className="text-slate-300">{support.toLocaleString()}</span>
                  </div>
                )}
                {backline > 0 && (
                  <div className="flex justify-between items-center text-[10px]">
                    <span className="text-slate-400">Backline</span>
                    <span className="text-slate-300">{backline.toLocaleString()}</span>
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
});

const MapComponent = ({
  mapMode = "diplomacy",
}) => {

  const identifyData = useGameStore(state => state.identifyData);
  const regionFills = useGameStore(state => state.regionFills);
  const gamePhase = useGameStore(state => state.gamePhase);
  const mapDataGeoJson = useGameStore(state => state.mapDataGeoJson);
  const regionsData = useGameStore(state => state.regionsData);
  const playersData = useGameStore(state => state.playersData);
  const userActions = useGameStore(state => state.userActions);
  const mapFocus = useGameStore(state => state.mapFocus);


  const containerRef = useRef(null);
  const stageRef = useRef(null);
  const scaleRef = useRef(1);
  const posRef = useRef({ x: 0, y: 0 });
  const wheelSyncTimerRef = useRef(null);
  const pinchResumeTimerRef = useRef(null);
  const lastPinchDistRef = useRef(null);
  const lastPinchCenterRef = useRef(null);
  const isPinchingRef = useRef(false);
  const mapFocusRef = useRef(mapFocus);
  mapFocusRef.current = mapFocus;

  const [regions, setRegions] = useState([]);
  const [scale, setScale] = useState(1);
  const [initialScale, setInitialScale] = useState(1);
  const [pos, setPos] = useState({ x: 0, y: 0 });
  const [isPinching, setIsPinching] = useState(false);
  const [dimensions, setDimensions] = useState({ width: 0, height: 0 });
  const [regionCentroid, setRegionsCentroids] = useState(new Map());
  const [hoveredRegionId, setHoveredRegionId] = useState(null);

  const regionById = useMemo(() => {
    const map = new Map();
    for (const r of regions) {
      map.set(r.id, r);
      map.set(String(r.id), r);
    }
    return map;
  }, [regions]);

  useEffect(() => {
    return () => {
      if (wheelSyncTimerRef.current) {
        clearTimeout(wheelSyncTimerRef.current);
      }
      if (pinchResumeTimerRef.current) {
        clearTimeout(pinchResumeTimerRef.current);
      }
    };
  }, []);

  useEffect(() => {
    const updateSize = () => {
      if (!containerRef.current) return;
      const { offsetWidth, offsetHeight } = containerRef.current;
      setDimensions(prev => (prev.width === offsetWidth && prev.height === offsetHeight ? prev : { width: offsetWidth, height: offsetHeight }));
    };
    const ro = new ResizeObserver(updateSize);
    if (containerRef.current) {
      ro.observe(containerRef.current);
      updateSize();
    }
    return () => ro.disconnect();
  }, []);

  useEffect(() => {
    if (!mapDataGeoJson) return;
    if (dimensions.width === 0 || dimensions.height === 0) return;
    const projection = geoMercator()
      .fitSize([dimensions.width, dimensions.height], mapDataGeoJson);
    const pathGenerator = geoPath(projection);
    const localCentoId = new Map();
    const paths = mapDataGeoJson.features.map((feature, i) => {
      const centroid = pathGenerator.centroid(feature);
      localCentoId.set(`${feature.properties.id}`, centroid);
      return {
        id: feature.properties?.id || i,
        name: feature.properties?.nazwa || `Region ${i}`,
        d: pathGenerator(feature),
        centroid,
      };
    });

    setRegions(paths);
    setRegionsCentroids(localCentoId);
    setInitialScale(1);
    if (!mapFocusRef.current) {
      scaleRef.current = 1;
      posRef.current = { x: 0, y: 0 };
      setScale(1);
      setPos({ x: 0, y: 0 });
    }
  }, [dimensions, mapDataGeoJson]);

  // Automatyczne zbliżenie/kamera na wskazane regiony (np. w samouczku przy planowaniu ataku)
  useEffect(() => {
    if (!mapFocus || dimensions.width === 0 || dimensions.height === 0 || regionCentroid.size === 0) return;

    const rId = String(mapFocus.regionId);
    const tId = mapFocus.targetRegionId ? String(mapFocus.targetRegionId) : null;

    const c1 = regionCentroid.get(rId) || regionCentroid.get(Number(rId));
    const c2 = tId ? (regionCentroid.get(tId) || regionCentroid.get(Number(tId))) : null;

    if (c1) {
      const targetX = c2 ? (c1[0] + c2[0]) / 2 : c1[0];
      const targetY = c2 ? (c1[1] + c2[1]) / 2 : c1[1];
      const newScale = clamp(mapFocus.scale || 1.7, 1, MAX_SCALE);

      // Przesunięcie środka ekranu (dok na dole po prawej stronie)
      const screenCenterX = dimensions.width > 1024 ? dimensions.width * 0.42 : dimensions.width * 0.5;
      const screenCenterY = dimensions.height > 800 ? dimensions.height * 0.42 : dimensions.height * 0.38;

      const rawPos = {
        x: screenCenterX - targetX * newScale,
        y: screenCenterY - targetY * newScale
      };

      const clampedPos = clampPosition(rawPos, newScale, dimensions.width, dimensions.height);
      scaleRef.current = newScale;
      posRef.current = clampedPos;
      setScale(newScale);
      setPos(clampedPos);
    }
  }, [mapFocus, dimensions, regionCentroid]);

  const handleDragStart = useCallback(() => {
    if (isPinchingRef.current) return;
    setHoveredRegionId(null);
  }, []);

  const handleDragMove = useCallback((e) => {
    if (isPinchingRef.current) return;
    const newPos = clampPosition(
      { x: e.target.x(), y: e.target.y() },
      scaleRef.current,
      dimensions.width,
      dimensions.height
    );
    e.target.position(newPos);
    posRef.current = newPos;
  }, [dimensions.width, dimensions.height]);

  const handleDragEnd = useCallback((e) => {
    if (isPinchingRef.current) return;
    const newPos = clampPosition(
      { x: e.target.x(), y: e.target.y() },
      scaleRef.current,
      dimensions.width,
      dimensions.height
    );
    e.target.position(newPos);
    posRef.current = newPos;
    setPos(newPos);
  }, [dimensions.width, dimensions.height]);

  const applyZoom = useCallback((stage, anchorFrom, anchorTo, unclampedScale, { syncReact = true } = {}) => {
    const oldScale = scaleRef.current;
    const oldPos = posRef.current;
    const newScale = clamp(unclampedScale, initialScale, MAX_SCALE);

    const pointTo = {
      x: (anchorFrom.x - oldPos.x) / oldScale,
      y: (anchorFrom.y - oldPos.y) / oldScale,
    };

    const newPos = {
      x: anchorTo.x - pointTo.x * newScale,
      y: anchorTo.y - pointTo.y * newScale,
    };

    const clampedPos = clampPosition(
      newPos,
      newScale,
      dimensions.width,
      dimensions.height
    );

    scaleRef.current = newScale;
    posRef.current = clampedPos;

    // Natychmiastowa transformacja w Konva bez wywoływania re-renderu Reacta na każdą klatkę
    stage.scale({ x: newScale, y: newScale });
    stage.position(clampedPos);
    stage.batchDraw();

    if (!syncReact) return;

    // Natychmiast przełącz warstwy przy przekroczeniu progu 1.2, w przeciwnym razie debounce synchronizacji tekstu
    const crossedThreshold = (oldScale < 1.2 && newScale >= 1.2) || (oldScale >= 1.2 && newScale < 1.2);
    if (wheelSyncTimerRef.current) {
      clearTimeout(wheelSyncTimerRef.current);
    }
    if (crossedThreshold) {
      setScale(newScale);
      setPos(clampedPos);
    } else {
      wheelSyncTimerRef.current = setTimeout(() => {
        setScale(scaleRef.current);
        setPos(posRef.current);
      }, 60);
    }
  }, [initialScale, dimensions.width, dimensions.height]);

  const handleWheel = useCallback((e) => {
    e.evt.preventDefault();
    const stage = e.target.getStage();
    if (!stage) return;
    const pointer = stage.getPointerPosition();
    if (!pointer) return;

    const oldScale = scaleRef.current;
    const scaleBy = 1.1;
    const direction = e.evt.deltaY > 0 ? 1 : -1;
    const unclampedScale =
      direction > 0 ? oldScale / scaleBy : oldScale * scaleBy;

    applyZoom(stage, pointer, pointer, unclampedScale);
  }, [applyZoom]);

  const getTouchMetrics = (touches, stage) => {
    const rect = stage.container().getBoundingClientRect();
    const p1 = {
      x: touches[0].clientX - rect.left,
      y: touches[0].clientY - rect.top,
    };
    const p2 = {
      x: touches[1].clientX - rect.left,
      y: touches[1].clientY - rect.top,
    };
    return {
      dist: Math.hypot(p1.x - p2.x, p1.y - p2.y),
      center: {
        x: (p1.x + p2.x) / 2,
        y: (p1.y + p2.y) / 2,
      },
    };
  };

  const handleTouchStart = useCallback((e) => {
    const touches = e.evt.touches;
    if (!touches || touches.length < 2) return;

    e.evt.preventDefault();
    const stage = stageRef.current || e.target.getStage();
    if (!stage) return;

    if (pinchResumeTimerRef.current) {
      clearTimeout(pinchResumeTimerRef.current);
      pinchResumeTimerRef.current = null;
    }
    if (wheelSyncTimerRef.current) {
      clearTimeout(wheelSyncTimerRef.current);
      wheelSyncTimerRef.current = null;
    }

    isPinchingRef.current = true;
    setIsPinching(true);
    setHoveredRegionId(null);
    stage.stopDrag();
    stage.getLayers().forEach((layer) => layer.listening(false));

    const { dist, center } = getTouchMetrics(touches, stage);
    lastPinchDistRef.current = dist;
    lastPinchCenterRef.current = center;
  }, []);

  const handleTouchMove = useCallback((e) => {
    const touches = e.evt.touches;
    if (!touches) return;

    if (touches.length < 2) {
      if (isPinchingRef.current) {
        e.evt.preventDefault();
      }
      return;
    }

    e.evt.preventDefault();
    const stage = stageRef.current || e.target.getStage();
    if (!stage) return;

    if (!isPinchingRef.current) {
      isPinchingRef.current = true;
      setIsPinching(true);
      setHoveredRegionId(null);
      stage.stopDrag();
      stage.getLayers().forEach((layer) => layer.listening(false));
    }

    const { dist, center } = getTouchMetrics(touches, stage);
    if (!lastPinchDistRef.current || !lastPinchCenterRef.current) {
      lastPinchDistRef.current = dist;
      lastPinchCenterRef.current = center;
      return;
    }

    if (lastPinchDistRef.current > 0 && dist > 0) {
      const unclampedScale = scaleRef.current * (dist / lastPinchDistRef.current);
      // Podczas gestu pinch aktualizujemy wyłącznie Konva (bez re-renderów Reacta co 60ms)
      applyZoom(stage, lastPinchCenterRef.current, center, unclampedScale, { syncReact: false });
    }

    lastPinchDistRef.current = dist;
    lastPinchCenterRef.current = center;
  }, [applyZoom]);

  const handleTouchEnd = useCallback((e) => {
    const touches = e.evt.touches;
    if (touches && touches.length >= 2) return;

    lastPinchDistRef.current = null;
    lastPinchCenterRef.current = null;

    if (!isPinchingRef.current) return;

    if (wheelSyncTimerRef.current) {
      clearTimeout(wheelSyncTimerRef.current);
      wheelSyncTimerRef.current = null;
    }
    setScale(scaleRef.current);
    setPos(posRef.current);

    if (!touches || touches.length === 0) {
      const stage = stageRef.current || e.target.getStage();
      if (pinchResumeTimerRef.current) {
        clearTimeout(pinchResumeTimerRef.current);
      }
      pinchResumeTimerRef.current = setTimeout(() => {
        isPinchingRef.current = false;
        setIsPinching(false);
        if (stage) {
          stage.getLayers().forEach((layer) => layer.listening(true));
        }
        pinchResumeTimerRef.current = null;
      }, 60);
    }
  }, []);
  // ------------------------ //

  return (
    <div ref={containerRef} className="w-full h-full relative touch-none select-none">
      {dimensions.width > 0 && dimensions.height > 0 && (
        <Stage
          ref={stageRef}
          width={dimensions.width}
          height={dimensions.height}
          scaleX={isPinching ? scaleRef.current : scale}
          scaleY={isPinching ? scaleRef.current : scale}
          x={isPinching ? posRef.current.x : pos.x}
          y={isPinching ? posRef.current.y : pos.y}
          draggable={!isPinching}
          dragDistance={6}
          onDragStart={handleDragStart}
          onDragMove={handleDragMove}
          onDragEnd={handleDragEnd}
          onWheel={handleWheel}
          onTouchStart={handleTouchStart}
          onTouchMove={handleTouchMove}
          onTouchEnd={handleTouchEnd}
          onTouchCancel={handleTouchEnd}
        >
          {gamePhase === "in_game" && (
            <GameplayLayer
              regions={regions}
              scale={scale}
              mapMode={mapMode}
              regionCentroid={regionCentroid}
              onRegionHover={setHoveredRegionId}
              dimensions={dimensions}
            />
          )}

          {gamePhase === "region_selection" && (
            <RegionSelectionLayer
              regions={regions}
              mapMode={mapMode}
              regionFills={regionFills}
              scale={scale}
              userColor={identifyData.user_color}
              dimensions={dimensions}
            />
          )}

        </Stage>
      )}

      {/* RENDER TOOLTIP DLA HOVEROWANEGO REGIONU */}
      <MapTooltip
        hoveredRegionId={hoveredRegionId}
        regionCentroid={regionCentroid}
        regionById={regionById}
        regionsData={regionsData}
        playersData={playersData}
        userActions={userActions}
        scale={scale}
        pos={pos}
        dimensions={dimensions}
      />

    </div>
  );
};

export default MapComponent;
