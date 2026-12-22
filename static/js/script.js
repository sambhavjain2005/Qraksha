// Mobile navbar

function toggleMenu() {
    document.getElementById("navbar").classList.toggle("active");
}


// Image slider

let images = [
    "/static/images/helmet.png",
    "/static/images/bag.png",
    "/static/images/activa.png",
    "/static/images/car.png"
];

let index = 0;

function nextSlide() {

    index = (index + 1) % images.length;

    document.getElementById("slide").src = images[index];
}

function previousSlide() {

    index = (index - 1 + images.length) % images.length;

    document.getElementById("slide").src = images[index];
}

// Automatic slider

setInterval(nextSlide, 3000);