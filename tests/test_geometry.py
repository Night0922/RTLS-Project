from src.geo.geometry import point_in_polygon, point_in_zone

def test_point_in_polygon_square():
    square = [(0,0), (10,0), (10,10), (0,10)]
    assert point_in_polygon((5,5), square) is True
    assert point_in_polygon((15,5), square) is False

def test_point_in_zone_bbox_fast_path():
    square = [(0,0), (10,0), (10,10), (0,10)]
    assert point_in_zone((5,5), square) is True
    assert point_in_zone((-1,-1), square) is False