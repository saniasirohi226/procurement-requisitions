import React, { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';

export function useHeroVisibility(heroRef) {
  const [isVisible, setIsVisible] = useState(true);
  const [tabVisible, setTabVisible] = useState(
    typeof document !== 'undefined' ? document.visibilityState === 'visible' : true
  );

  useEffect(() => {
    const heroEl = heroRef.current;
    if (!heroEl || typeof IntersectionObserver === 'undefined') {
      return undefined;
    }

    const observer = new IntersectionObserver(
      (entries) => {
        if (entries[0]) {
          setIsVisible(entries[0].isIntersecting);
        }
      },
      { threshold: 0.05 }
    );
    observer.observe(heroEl);

    const handleVisibilityChange = () => {
      setTabVisible(document.visibilityState === 'visible');
    };
    document.addEventListener('visibilitychange', handleVisibilityChange);

    return () => {
      observer.disconnect();
      document.removeEventListener('visibilitychange', handleVisibilityChange);
    };
  }, [heroRef]);

  return !isVisible || !tabVisible;
}

export function ConveyorHeroBackdrop() {
  return (
    <div className="portal-hero-backdrop" aria-hidden="true">
      <svg
        className="portal-hero-svg"
        viewBox="0 0 1440 520"
        preserveAspectRatio="xMidYMid slice"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
      >
        <defs>
          {/* 3D Isometric Kraft Cardboard Box */}
          <g id="portal-kraft-box">
            <polygon points="-68,-12 0,28 84,-21 16,-61" fill="#191C1D" fillOpacity="0.22" />
            <polygon
              points="-66,-14 0,24 0,-26 -66,-64"
              fill="#B58E68"
              stroke="#6F4E30"
              strokeWidth="1"
              strokeLinejoin="round"
            />
            <polygon
              points="0,24 80,-22 80,-72 0,-26"
              fill="#9E7752"
              stroke="#6F4E30"
              strokeWidth="1"
              strokeLinejoin="round"
            />
            <polygon
              points="-66,-64 0,-26 80,-72 14,-110"
              fill="#CFA983"
              stroke="#6F4E30"
              strokeWidth="1"
              strokeLinejoin="round"
            />
            <polygon points="-38,-80 28,-42 42,-50 -24,-88" fill="#DFBE9B" fillOpacity="0.85" />
            <polygon points="28,-42 42,-50 42,-36 28,-28" fill="#C49B72" fillOpacity="0.85" />
          </g>

          {/* 3D Isometric White Box */}
          <g id="portal-white-box">
            <polygon points="-60,-10 0,24 72,-18 12,-52" fill="#191C1D" fillOpacity="0.22" />
            <polygon
              points="-58,-12 0,21 0,-25 -58,-58"
              fill="#E1E3E3"
              stroke="#889393"
              strokeWidth="1"
              strokeLinejoin="round"
            />
            <ellipse
              cx="-38"
              cy="-24"
              rx="8"
              ry="11"
              transform="skewY(30)"
              fill="#889393"
              fillOpacity="0.7"
            />
            <polygon
              points="0,21 68,-18 68,-64 0,-25"
              fill="#C7CACA"
              stroke="#889393"
              strokeWidth="1"
              strokeLinejoin="round"
            />
            <polygon
              points="-58,-58 0,-25 68,-64 10,-97"
              fill="#F5F7F7"
              stroke="#889393"
              strokeWidth="1"
              strokeLinejoin="round"
            />
          </g>

          {/* Repeating Belt Slat Dividers along -30deg track */}
          <g id="portal-belt-slats">
            <line x1="-1680" y1="980" x2="-1598" y2="1028" stroke="#252829" strokeWidth="3" />
            <line x1="-1560" y1="910" x2="-1478" y2="958" stroke="#252829" strokeWidth="3" />
            <line x1="-1440" y1="840" x2="-1358" y2="888" stroke="#252829" strokeWidth="3" />
            <line x1="-1320" y1="770" x2="-1238" y2="818" stroke="#252829" strokeWidth="3" />
            <line x1="-1200" y1="700" x2="-1118" y2="748" stroke="#252829" strokeWidth="3" />
            <line x1="-1080" y1="630" x2="-998" y2="678" stroke="#252829" strokeWidth="3" />
            <line x1="-960" y1="560" x2="-878" y2="608" stroke="#252829" strokeWidth="3" />
            <line x1="-840" y1="490" x2="-758" y2="538" stroke="#252829" strokeWidth="3" />
            <line x1="-720" y1="420" x2="-638" y2="468" stroke="#252829" strokeWidth="3" />
            <line x1="-600" y1="350" x2="-518" y2="398" stroke="#252829" strokeWidth="3" />
            <line x1="-480" y1="280" x2="-398" y2="328" stroke="#252829" strokeWidth="3" />
            <line x1="-360" y1="210" x2="-278" y2="258" stroke="#252829" strokeWidth="3" />
            <line x1="-240" y1="140" x2="-158" y2="188" stroke="#252829" strokeWidth="3" />
            <line x1="-120" y1="70" x2="-38" y2="118" stroke="#252829" strokeWidth="3" />
            <line x1="0" y1="0" x2="82" y2="48" stroke="#252829" strokeWidth="3" />
            <line x1="120" y1="-70" x2="202" y2="-22" stroke="#252829" strokeWidth="3" />
            <line x1="240" y1="-140" x2="322" y2="-92" stroke="#252829" strokeWidth="3" />
            <line x1="360" y1="-210" x2="442" y2="-162" stroke="#252829" strokeWidth="3" />
            <line x1="480" y1="-280" x2="562" y2="-232" stroke="#252829" strokeWidth="3" />
            <line x1="600" y1="-350" x2="682" y2="-302" stroke="#252829" strokeWidth="3" />
            <line x1="720" y1="-420" x2="802" y2="-372" stroke="#252829" strokeWidth="3" />
            <line x1="840" y1="-490" x2="922" y2="-442" stroke="#252829" strokeWidth="3" />
            <line x1="960" y1="-560" x2="1042" y2="-512" stroke="#252829" strokeWidth="3" />
            <line x1="1080" y1="-630" x2="1162" y2="-582" stroke="#252829" strokeWidth="3" />
            <line x1="1200" y1="-700" x2="1282" y2="-652" stroke="#252829" strokeWidth="3" />
            <line x1="1320" y1="-770" x2="1402" y2="-722" stroke="#252829" strokeWidth="3" />
            <line x1="1440" y1="-840" x2="1522" y2="-792" stroke="#252829" strokeWidth="3" />
          </g>
        </defs>

        <rect width="1440" height="520" className="hero-svg-floor" />

        {/* Lane 1: Top-left diagonal conveyor going up-right */}
        <g transform="translate(120, 40)">
          <polygon points="-960,560 1200,-700 1282,-652 -878,608" className="hero-belt-surface" />
          <line x1="-960" y1="560" x2="1200" y2="-700" className="hero-belt-rail" strokeWidth="7" />
          <line x1="-878" y1="608" x2="1282" y2="-652" className="hero-belt-rail" strokeWidth="7" />
          <g className="iso-belt-flow">
            <use href="#portal-belt-slats" />
            <use href="#portal-kraft-box" transform="translate(-806, 532)" />
            <use href="#portal-kraft-box" transform="translate(-446, 322)" />
            <use href="#portal-kraft-box" transform="translate(-86, 112)" />
            <use href="#portal-kraft-box" transform="translate(274, -98)" />
            <use href="#portal-kraft-box" transform="translate(634, -308)" />
            <use href="#portal-kraft-box" transform="translate(994, -518)" />
          </g>
        </g>

        {/* Lane 2: Center diagonal conveyor going down-left */}
        <g transform="translate(360, 290)">
          <polygon points="-960,560 1320,-770 1402,-722 -878,608" className="hero-belt-surface" />
          <line x1="-960" y1="560" x2="1320" y2="-770" className="hero-belt-rail" strokeWidth="7" />
          <line x1="-878" y1="608" x2="1402" y2="-722" className="hero-belt-rail" strokeWidth="7" />
          <g className="iso-belt-flow-down">
            <use href="#portal-belt-slats" />
            <use href="#portal-white-box" transform="translate(-864, 564)" />
            <use href="#portal-kraft-box" transform="translate(-446, 322)" />
            <use href="#portal-white-box" transform="translate(-144, 144)" />
            <use href="#portal-kraft-box" transform="translate(274, -98)" />
            <use href="#portal-white-box" transform="translate(576, -276)" />
            <use href="#portal-kraft-box" transform="translate(994, -518)" />
          </g>
        </g>

        {/* Lane 3: Bottom-right diagonal conveyor going up-right */}
        <g transform="translate(880, 385)">
          <polygon points="-960,560 1200,-700 1282,-652 -878,608" className="hero-belt-surface" />
          <line x1="-960" y1="560" x2="1200" y2="-700" className="hero-belt-rail" strokeWidth="7" />
          <line x1="-878" y1="608" x2="1282" y2="-652" className="hero-belt-rail" strokeWidth="7" />
          <g className="iso-belt-flow">
            <use href="#portal-belt-slats" />
            <use href="#portal-kraft-box" transform="translate(-866, 567)" />
            <use href="#portal-kraft-box" transform="translate(-506, 357)" />
            <use href="#portal-kraft-box" transform="translate(-146, 147)" />
            <use href="#portal-kraft-box" transform="translate(214, -63)" />
            <use href="#portal-kraft-box" transform="translate(574, -273)" />
            <use href="#portal-kraft-box" transform="translate(934, -483)" />
          </g>
        </g>
      </svg>
    </div>
  );
}

export function PortalHero() {
  const heroRef = useRef(null);
  const paused = useHeroVisibility(heroRef);

  return (
    <main className="portal-hero-main">
      <section
        ref={heroRef}
        className={`portal-hero ${paused ? 'is-paused' : ''}`}
        aria-labelledby="portal-hero-heading"
      >
        <ConveyorHeroBackdrop />

        <div className="portal-hero-inner">
          <div className="portal-hero-card">
            <div className="portal-eyebrow">
              <span className="material-symbols-outlined portal-eyebrow-icon" aria-hidden="true">
                conveyor_belt
              </span>
              <span>Requisition &amp; Receiving Workflow</span>
            </div>

            <h1 id="portal-hero-heading" className="portal-hero-title">
              Procurement Portal
            </h1>

            <p className="portal-hero-copy">
              Create purchase requisitions, manage line items, route approvals within spending
              limits, and track ordered deliveries through receiving and audit history.
            </p>

            <div className="portal-hero-actions">
              <Link to="/login" className="btn btn-primary">
                <span>Sign in</span>
                <span className="material-symbols-outlined" aria-hidden="true">
                  arrow_forward
                </span>
              </Link>
            </div>
          </div>
        </div>
      </section>
    </main>
  );
}
