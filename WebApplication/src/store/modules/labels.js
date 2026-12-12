import api from "../../orthancApi"
import store from "../../store"
import _ from "lodash"


///////////////////////////// STATE
const state = () => ({
    allLabels: [],    // all labels in Orthanc
    loaded: false,
    canShowStudiesWithoutLabels: false,
    hasAccessToAllLabels: false
})

///////////////////////////// GETTERS
const getters = {
}

///////////////////////////// MUTATIONS

const mutations = {
    setLabels(state, { allLabels }) {
        state.allLabels = allLabels;
    },
    setLoaded(state) {
        state.loaded = true;
    },
    setCanShowStudiesWithoutLabels(state) {
        state.canShowStudiesWithoutLabels = true;
    },
    setHasAccessToAllLabels(state) {
        state.hasAccessToAllLabels = true;
    }
}

///////////////////////////// ACTIONS

const actions = {
    async refresh({ commit }) {
        const allLabels = await api.loadAllLabels();
        if (!_.isEqual(allLabels, store.state.labels.allLabels)) {
            commit('setLabels', { allLabels: allLabels });
        }

        let showStudiesWithoutLabels = false;
        let hasAccessToAllLabels = true;

        if (store.state.configuration.system.ApiVersion >= 30 && allLabels.length > 0) {
            if (store.state.configuration.userProfile) { // only the users who have access to all labels can see this option !
                hasAccessToAllLabels = store.state.configuration.userProfile["authorized-labels"].length == 1 && store.state.configuration.userProfile["authorized-labels"][0] == "*";
                showStudiesWithoutLabels = hasAccessToAllLabels;
            } else {
                showStudiesWithoutLabels = true;
            }
            if (showStudiesWithoutLabels) {
                commit('setCanShowStudiesWithoutLabels');
            }
        }
        if (hasAccessToAllLabels) {
            commit('setHasAccessToAllLabels');
        }

        commit('setLoaded');
    }
}



///////////////////////////// EXPORT

export default {
    namespaced: true,
    state,
    getters,
    mutations,
    actions,
}