(() => {
  "use strict";
  const status = document.getElementById("wx-up");
  const body = document.getElementById("wx-body");
  const forecast = document.getElementById("wx-f");
  if (!status || !body || !forecast || location.protocol === "file:") return;

  const codes = {
    0:"晴", 1:"晴间多云", 2:"多云", 3:"阴", 45:"雾", 48:"雾凇",
    51:"小毛雨", 53:"毛雨", 55:"大毛雨", 56:"冻毛雨", 57:"强冻毛雨",
    61:"小雨", 63:"中雨", 65:"大雨", 66:"冻雨", 67:"强冻雨",
    71:"小雪", 73:"中雪", 75:"大雪", 77:"米雪", 80:"阵雨", 81:"强阵雨",
    82:"暴阵雨", 85:"阵雪", 86:"强阵雪", 95:"雷阵雨", 96:"雷阵雨伴冰雹", 99:"强雷暴伴冰雹"
  };
  const directions = ["北","北东北","东北","东东北","东","东东南","东南","南东南","南","南西南","西南","西西南","西","西西北","西北","北西北"];
  const range = (n, min, max) => Number.isFinite(n) && n >= min && n <= max;
  const stamp = value => {
    if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}$/.test(value)) return NaN;
    const time = Date.parse(value.replace(" ", "T") + ":00+08:00");
    if (!Number.isFinite(time)) return NaN;
    const check = new Date(time + 8 * 3600000).toISOString().slice(0, 16);
    return check === value.replace(" ", "T") ? time : NaN;
  };
  const dayOf = t => new Date(t + 8 * 3600000).toISOString().slice(0, 10);
  const strong = s => Object.assign(document.createElement("b"), {textContent: s});

  async function refresh() {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 6000);
    try {
      const response = await fetch("_wx/now.json", {cache: "no-store", signal: controller.signal});
      if (!response.ok) throw Error("HTTP");
      const data = await response.json();
      const now = Date.now();
      const updated = stamp(data?.updated);
      const c = data?.current;
      const observedAt = stamp(c?.time);
      if (![updated, observedAt].every(t => range(now - t, -15 * 60000, 3 * 3600000))) {
        throw Error("时间");
      }
      if (!range(c.temperature_2m, -100, 70) || !range(c.apparent_temperature, -120, 90)
        || !Object.hasOwn(codes, c.weather_code) || !Number.isInteger(c.weather_code)
        || !range(c.relative_humidity_2m, 0, 100) || !range(c.cloud_cover, 0, 100)
        || !range(c.wind_direction_10m, 0, 360) || !range(c.wind_speed_10m, 0, 500)
        || !range(c.wind_gusts_10m, 0, 500)) throw Error("当前字段");

      const today = dayOf(now);
      const yesterday = dayOf(now - 86400000);
      const daily = Array.isArray(data.daily) ? data.daily.slice(0, 4) : [];
      const rows = (daily[0]?.d === yesterday ? daily.slice(1) : daily).slice(0, 3);
      const spansMidnight = dayOf(updated) === yesterday && daily[0]?.d === yesterday && rows.length === 2;
      if ((rows.length !== 3 && !spansMidnight) || !rows.every((x, i) =>
        x?.d === (i === 0 ? today : dayOf(now + i * 86400000)) && range(x.tmin, -100, 70)
        && range(x.tmax, x.tmin, 70) && range(x.p, 0, 3000) && range(x.pp, 0, 100))) {
        throw Error("逐日字段");
      }
      const direction = directions[Math.round(c.wind_direction_10m / 22.5) % 16];
      const details = Object.assign(document.createElement("span"), {
        className: "wx-n",
        textContent: `体感 ${c.apparent_temperature.toFixed(1)} ℃　湿度 ${c.relative_humidity_2m}%　${direction}风 ${c.wind_speed_10m.toFixed(1)} km/h（阵风 ${c.wind_gusts_10m.toFixed(0)} km/h）　云量 ${c.cloud_cover}%`
      });
      body.replaceChildren(strong(`${c.temperature_2m.toFixed(1)} ℃`), `　${codes[c.weather_code]}　`, details);
      forecast.replaceChildren(strong(`今起${rows.length === 3 ? "三" : "两"}天 · 模型预报`));
      for (const x of rows) {
        forecast.append(document.createElement("br"),
          `${x.d.slice(5)}　${x.tmin.toFixed(0)}～${x.tmax.toFixed(0)} ℃　降雨 ${x.p.toFixed(1)} mm（概率 ${x.pp}%）`);
      }
      forecast.append(Object.assign(document.createElement("div"), {
        className: "wx-n",
        textContent: `Open-Meteo · 当前模型时刻 ${c.time.slice(5, 16).replace("T", " ")}（北京时间）`
      }));
      forecast.hidden = false;
      status.textContent = `${data.updated.slice(5, 16).replace("T", " ")} 更新（北京时间）`;
    } catch {
      status.textContent = "暂不可用";
      body.textContent = "天气数据无法读取、格式不完整或已超过时效。出门、下地和避险前请查当地气象预报与预警。";
      forecast.hidden = true;
      forecast.replaceChildren();
    } finally {
      clearTimeout(timer);
    }
  }
  refresh();
})();
