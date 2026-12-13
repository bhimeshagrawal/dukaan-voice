/*!
 * Adapted from SmoothUI's Siri Orb.
 * https://github.com/educlopez/smoothui
 * MIT License
 * Copyright (c) 2024 Eduardo Calvo
 *
 * Permission is hereby granted, free of charge, to any person obtaining a copy
 * of this software and associated documentation files (the "Software"), to deal
 * in the Software without restriction, including without limitation the rights
 * to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
 * copies of the Software, and to permit persons to whom the Software is
 * furnished to do so, subject to the following conditions:
 *
 * The above copyright notice and this permission notice shall be included in all
 * copies or substantial portions of the Software.
 *
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 * IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 * FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 * AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 * LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 * OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
 * SOFTWARE.
 */
import { animate } from "motion";
import { useReducedMotion } from "motion/react";
import { useEffect, useRef } from "react";

export default function VoiceOrb({ animating }) {
  const gradient = useRef(null);
  const reducedMotion = useReducedMotion();

  useEffect(() => {
    if (!animating || reducedMotion) return;
    const layer = gradient.current;
    const animation = animate(0, 360, {
      duration: 12,
      ease: "linear",
      repeat: Infinity,
      onUpdate: (angle) => layer.style.setProperty("--orb-angle", `${angle}deg`),
    });
    return () => {
      animation.stop();
      layer.style.removeProperty("--orb-angle");
    };
  }, [animating, reducedMotion]);

  return (
    <span className="mic-gradient-orb" aria-hidden="true">
      <span ref={gradient} className="mic-gradient-flow" />
    </span>
  );
}
