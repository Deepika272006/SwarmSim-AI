from backend.app.mapping.virtual_environment import VirtualEnvironment


def main():
    legacy = VirtualEnvironment()
    assert len(legacy.obstacles) == 3 and legacy.is_occupied(40, 20)
    print('PASS: legacy geometry')
    make = VirtualEnvironment.from_deployment
    for profile in ('urban','rural','forest','coastal','mountain','disaster'):
        a = make(13.08, 80.27, profile)
        b = make(19.07, 72.87, profile)
        assert a.obstacles == make(13.08, 80.27, profile).obstacles
        assert a.obstacles != b.obstacles
        for o in a.obstacles:
            assert 35 <= o['north_min'] < o['north_max'] <= 100
            assert 0 <= o['east_min'] < o['east_max'] <= 150
            assert a.is_occupied(o['north_min'], o['east_min'])
            for other in a.obstacles:
                if other is o: continue
                assert (o['north_max']+8 <= other['north_min'] or other['north_max']+8 <= o['north_min'] or o['east_max']+8 <= other['east_min'] or other['east_max']+8 <= o['east_min'])
        print('PASS:', profile, 'reproducibility, variation, bounds and spacing')
    for args in [(91,0), (0,181), (float('nan'),0), (0,0,'invalid')]:
        try: make(*args)
        except ValueError: pass
        else: raise AssertionError('Invalid input accepted')
    print('PASS: invalid inputs rejected')

if __name__ == '__main__': main()
