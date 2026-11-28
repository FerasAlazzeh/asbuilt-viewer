
var clockwise_rotate = L.Control.extend({

    options: {
        position: 'topleft'
    },


    onAdd: function (map) {
        let rot_angle =  0;
        var container = L.DomUtil.create('div', 'leaflet-bar leaflet-control leaflet-control-custom');
        container.style.cursor = 'pointer';
        container.style.backgroundColor = 'white';
        container.style.width = '30px';
        container.style.height = '30px';
        container.title="Rotate clockwise";
        container.style.backgroundImage = "url(/static/asbuilt/img/clockwise.png)";
        container.style.backgroundSize = "30px 30px";

        container.onmouseover = function(){
            container.style.backgroundColor = '#f4f4f4';
        };
        container.onmouseout = function(){
            container.style.backgroundColor = 'white';
        };

        container.onclick = function(){
            rotateFromButton();
        };

        function rotateFromButton() {
            map.setBearing(rot_angle =  rot_angle + 90);
        }
        return container;
    },

});


