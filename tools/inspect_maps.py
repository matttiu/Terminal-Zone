import maps.cordon as cordon
import maps.garbage as garbage
m1 = cordon.get_map()
print('Cordon locations:', list(m1.locations.keys()))
for name, loc in m1.locations.items():
    print('-', name, 'owner=', getattr(loc,'owner',None), 'transition_to=', getattr(loc,'transition_to',None))

m2 = garbage.get_map()
print('\nGarbage locations:', list(m2.locations.keys()))
for name, loc in m2.locations.items():
    print('-', name, 'owner=', getattr(loc,'owner',None), 'transition_to=', getattr(loc,'transition_to',None))
